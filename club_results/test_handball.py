"""Synthetic fixtures: these tests do not prove a successful live deployment."""
import copy
import json
from datetime import datetime, timezone
import pytest
from bs4 import BeautifulSoup
from club_results import parsers as p
from club_results.collector import Fetcher, FetchError, collect, check_loss

BASE = 'https://hvbrandenburg-handball.liga.nu/cgi-bin/WebObjects/nuLigaHBDE.woa/wa/groupPage?championship=HVBrandenburg+2026+%2F+2027&group=123'
SSV = 'Schönwalder SV 53'

def table(headers, values):
    return '<table><thead><tr>' + ''.join('<th>' + h + '</th>' for h in headers) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join('<td>' + str(c) + '</td>' for c in r) + '</tr>' for r in values) + '</tbody></table>'

def hb_standings():
    return '<h2>Tabelle</h2>' + table(['','Rang','Mannschaft','Begegnungen','S','U','N','Tore','+/-','Punkte'], [
        ['',1,'Gegner A',2,2,0,0,'40:20','+20','4:0'], ['',2,SSV,2,0,0,2,'20:40','-20','0:4']])

def hb_games(values=None):
    return table(['Tag','Datum','Zeit','Ort','Nr.','Heimmannschaft','Gastmannschaft','','',''], values or [
        ['Sa','12.09.2026','15:00','4620','1001',SSV,'Gegner A','27:39','',''],
        ['','','18:00','4620','1002','Gegner B',SSV,'Sch./Must.','',''],
        ['Sa','10.10.2026','18:15','4620','1003',SSV,'Gegner C','','','']])

def hb_teams_html():
    return '<h1>Schönwalder SV 53</h1>' + table(['Mannschaft','Liga','Mannschaftsverantwortlicher'], [
        ['Männer',f'<a href="{BASE}">Testliga</a>','Dieser Kontakt darf nicht übernommen werden'],
        ['Vorjahr',f'<a href="{BASE.replace("2026","2025").replace("2027","2026")}&old=1">Vorjahresliga</a>','Privatkontakt']])

def club_search():
    return ('<a href="leaguePage?championship=HVBrandenburg+2026+%2F+2027">Saison 2026/27</a>'
            '<form><input name="club" value="33547"><select name="searchTimeRange">'
            '<option value="13-1">2026/27</option></select><select name="selectedTeamId">'
            '<option value="100">2026/27: Männer</option><option value="200">2026/27: gemischte Jugend E</option>'
            '<option value="300">2025/26: Frauen</option></select></form>')

@pytest.mark.parametrize('name', [SSV,'Schönwalder SV 1953','Schoenwalder SV 53','Schönwalder SV 53 II'])
def test_team_aliases(name):
    assert p.is_ssv(name)

@pytest.mark.parametrize('name', ['SSV Falkensee','SSV','SV Schönwalde','Gegner Schönwalder SV 53'])
def test_no_false_team_alias(name):
    assert not p.is_ssv(name)

@pytest.mark.parametrize('date,offset', [('12.09.2026','+02:00'),('12.01.2027','+01:00')])
def test_timezone(date,offset):
    assert p.date_fields(date,'15:00')['startsAt'].endswith(offset)

def test_unknown_time_stays_unknown():
    data=p.date_fields('12.09.2026','offen')
    assert data['date']=='2026-09-12' and data['startsAt'] is None and data['time'] is None

def test_invalid_date_rejected():
    with pytest.raises(p.ParseError): p.date_fields('31.02.2026','15:00')

def test_rowspan():
    html='<table><tr><td rowspan="2">Datum</td><td>1</td></tr><tr><td>2</td></tr></table>'
    grid=p.rows(BeautifulSoup(html,'html.parser').table)
    assert [[p.text(c) for c in r] for r in grid]==[['Datum','1'],['Datum','2']]

def test_discovery_current_season_no_contacts():
    teams=p.handball_teams(hb_teams_html(),2026)
    assert len(teams)==1 and teams[0]['label']=='Männer'
    assert 'Kontakt' not in json.dumps(teams)

def test_unknown_season_rejected():
    with pytest.raises(p.ParseError): p.handball_teams(hb_teams_html(),2024)

def test_handball_table():
    rows=p.handball_standings(hb_standings())['rows']
    assert rows[1]['isSSV'] and rows[1]['points']=='0:4' and rows[1]['difference']==-20

def test_table_column_reordering():
    result=p.handball_standings(table(['Punkte','Mannschaft','Tore','Rang','Begegnungen'],[['0:0',SSV,'0:0',1,0]]))
    assert result['rows'][0]['rank']==1

def test_withdrawn_row_not_zero():
    html=hb_standings().replace('<td>2</td><td>Schönwalder SV 53</td><td>2</td><td>0</td><td>0</td><td>2</td><td>20:40</td><td>-20</td><td>0:4</td>', '<td>2</td><td>Schönwalder SV 53</td><td></td><td colspan="6">zurückgezogen am 20.07.2026</td>')
    row=p.handball_standings(html)['rows'][1]
    assert row['status']=='withdrawn' and row['played'] is None and row['points'] is None

def test_minis_participants_not_standings():
    result=p.handball_standings('<h2>Teilnehmende Mannschaften</h2>'+table(['Raster','WR','Mannschaft'],[['-','',SSV],['-','','Gegner']]))
    assert result['kind']=='participants' and 'rank' not in result['rows'][0]

def test_missing_expected_table_is_error():
    with pytest.raises(p.ParseError): p.handball_standings('<h2>Tabelle</h2><p>Wartung</p>')

def test_schedule_link_discovered_not_guessed():
    target=BASE+'&displayDetail=meetings&displayTyp=vorrunde'
    assert p.handball_schedule_url(f'<a href="{target}">Spielplan (Gesamt)</a>',BASE)==target

def test_cup_direct_schedule():
    url=BASE.replace('HVBrandenburg','HVBr+Pokal')
    assert p.handball_schedule_url('<h2>Spielplan</h2>'+hb_games(),url)==url

def test_schedule_wrong_league_rejected():
    with pytest.raises(p.ParseError): p.handball_schedule_url(f'<a href="{BASE.replace("group=123","group=456")}">Spielplan (Gesamt)</a>',BASE)

def test_scores_and_date_inheritance_no_referees():
    result=p.handball_matches(hb_games(),'123',BASE,2026)
    assert len(result)==3 and result[0]['score']==[27,39]
    assert result[1]['date']=='2026-09-12' and result[1]['score'] is None
    assert 'Must' not in json.dumps(result)

def test_cancelled_game_not_finished():
    html=hb_games([['Sa','12.09.2026','abgesagt','4620','123',SSV,'Gegner','','','']])
    result=p.handball_matches(html,'123',BASE,2026)
    assert result[0]['state']=='cancelled' and result[0]['score'] is None

def test_non_numeric_official_status_not_score():
    html=hb_games([['Sa','12.09.2026','15:00','4620','123',SSV,'Gegner','WG','','']])
    item=p.handball_matches(html,'123',BASE,2026)[0]
    assert item['state']=='status' and item['score'] is None

def test_festival_not_claimed_as_ssv_match():
    hall='<span title="Sporthalle Nord"><a href="courtInfo?location=1">1405</a></span>'
    html=hb_games([['Sa','10.10.2026','10:00',hall,'0','Gegner A','angemeldete Mannschaften','0:0','',''],
                   ['','','14:00',hall,'0','Gegner A','angemeldete Mannschaften','','',''],
                   ['So','11.10.2026','abgesagt',hall,'0',SSV,'angemeldete Mannschaften','','','']])
    items=p.handball_matches(html,'123',BASE,2026,festivals=True)
    assert len({m['id'] for m in items})==3
    for m in items:
        assert m['kind']=='festival' and m['isHome'] is None and m['score'] is None
        assert m['number']==m['away']=='' and m['venue']['label']=='Sporthalle Nord'
    assert items[0]['home']=='Gegner A' and items[0]['state']=='scheduled'
    assert items[2]['home']==SSV and items[2]['state']=='cancelled'

def test_official_verdict_and_rescheduled_time():
    html=hb_games([['Sa','10.10.2026','10:00','','1',SSV,'Gegner A','WH','',''],
                   ['So','11.10.2026','14:00 v','','2','Gegner B',SSV,'','','']])
    html=html.replace('<td>WH</td>','<td title="Wertung gegen Heimmannschaft">WH</td>')
    html=html.replace('<td>14:00 v</td>','<td title="verlegt, ursprünglicher Termin: 09.10.2026 10:00">14:00 v</td>')
    verdict,moved=p.handball_matches(html,'123',BASE,2026)
    assert verdict['state']=='status' and verdict['score'] is None
    assert verdict['note']=='WH · Wertung gegen Heimmannschaft'
    assert (moved['state'],moved['date'],moved['time'])==('postponed','2026-10-11','14:00')

def test_duplicate_game_conflict_rejected():
    html=hb_games([['Sa','12.09.2026','15:00','','123',SSV,'Gegner','10:20','',''],['Sa','12.09.2026','15:00','','123',SSV,'Gegner','10:21','','']])
    with pytest.raises(p.ParseError): p.handball_matches(html,'123',BASE,2026)

def test_old_season_game_rejected():
    with pytest.raises(p.ParseError): p.handball_matches(hb_games().replace('12.09.2026','12.09.2025'),'123',BASE,2026)

@pytest.mark.parametrize('url',['http://ksv-volleyball-oberhavel.de/mixed_2.html','https://example.org/x','https://ksv-volleyball-oberhavel.de@evil.example/','https://ksv-volleyball-oberhavel.de:444/x'])
def test_allowlist_blocks_arbitrary_urls(url):
    with pytest.raises(p.ParseError): p.safe_source_url(url,BASE)

def test_loss_of_matches_rejected():
    with pytest.raises(p.ParseError): check_loss({'season':'2026/27','matches':[{}]*10},{'season':'2026/27','matches':[{}]*3})

def test_failure_retains_last_good_data():
    class F:
        def html(self,url): raise FetchError('timeout')
    old={'schemaVersion':1,'sport':'handball','lastSuccessAt':'2026-09-20T12:00:00+00:00','teams':[{'id':'hb-123','matches':[{'score':[10,20]}]}]}
    result=collect('handball',F(),copy.deepcopy(old),now=datetime(2026,9,23,tzinfo=timezone.utc))
    assert result['stale'] and result['teams'][0]['matches']==old['teams'][0]['matches']
    assert result['lastSuccessAt']==old['lastSuccessAt']

def test_robots_disallow_prevents_target_request():
    f=Fetcher(); urls=[]
    def request(url,limit):
        urls.append(url)
        return b'User-agent: *\nDisallow: /\n',{'content-type':'text/plain'}
    f._request=request
    try:
        with pytest.raises(FetchError): f.get(p.VB_MAIN)
        assert len(urls)==1 and urls[0].endswith('robots.txt')
    finally: f.close()

def test_robots_html_not_treated_as_permission():
    f=Fetcher(); f._request=lambda url,limit:(b'<html>Server error</html>',{'content-type':'text/html'})
    try:
        with pytest.raises(FetchError): f.get(p.VB_MAIN)
    finally: f.close()

def test_legacy_meta_encoding():
    f=Fetcher(); f.get=lambda url:(b'<meta charset="iso-8859-1"><h1>Sch\xf6nwalder</h1>',{'content-type':'text/html'})
    try: assert 'Schönwalder' in f.html(p.HB_CLUB)
    finally: f.close()

def test_collect_handball_uses_complete_schedule():
    schedule=BASE+'&displayDetail=meetings&displayTyp=vorrunde'
    e_group=BASE.replace('group=123','group=456')
    e_schedule=e_group+'&displayDetail=meetings&displayTyp=vorrunde'
    e_name=SSV+' (G JE)'
    e_match=['So','20.09.2026','11:00','','210',e_name,'Gegner E','10:6','','']
    search=club_search()
    extra=list(p.missing_handball_registrations(search,p.handball_teams(hb_teams_html(),2026),'2026/27'))
    assert len(extra)==1 and extra[0][0]=='gemischte Jugend E'
    _,club_fixtures,index=extra[0]
    pages={p.HB_CLUB:hb_teams_html(),p.HB_MEETINGS:search,
           BASE:hb_standings()+f'<a href="{schedule}">Spielplan (Gesamt)</a>',schedule:hb_games(),
           club_fixtures:table(['Nr.','Liga','Heimmannschaft','Gastmannschaft'],[['210','KOL mJE',e_name,'Gegner E']]),
           index:f'<a href="{e_group}">KOL mJE 1</a>',
           e_group:'<h1>Saison 2026/27<br>Jugendstaffel E I<br>Tabelle</h1>'+hb_standings().replace(SSV,e_name)+f'<a href="{e_schedule}">Spielplan (Gesamt)</a>',
           e_schedule:hb_games([e_match])}
    class F:
        def html(self,url):
            return pages[url]
    result=collect('handball',F(),now=datetime(2026,9,23,tzinfo=timezone.utc))
    assert not result['stale'] and len(result['teams'])==2 and len(result['teams'][0]['matches'])==3
    e_team=result['teams'][1]
    assert e_team['label']=='gemischte Jugend E' and e_team['standings']['rows'][1]['isSSV']
    assert e_team['matches'][0]['score']==[10,6] and e_team['matches'][0]['isHome']
    # A missing game must not be silently assigned to another group.
    pages[club_fixtures]=pages[club_fixtures].replace('210','999')
    failed=collect('handball',F(),result,now=datetime(2026,9,24,tzinfo=timezone.utc))
    assert failed['stale'] and failed['teams'][1]['matches']==e_team['matches']
