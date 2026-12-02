"""NiceGUI presentation for configurable relay events. No simulation formulas."""
import json
from pathlib import Path
from .diploma import diploma_html, ultimate_champion_html
from nicegui import ui
from engine.competition import ensure_event
from engine.competition_relay import simulate_event_stage
from engine.competition_analysis import relay_analysis, event_results, solo_ntnui_leader, victory_diplomas, ultimate_champion_diploma
from engine.analysis import time_text


_DISPLAY_NAMES = json.loads(
    (Path(__file__).resolve().parents[1] / 'competitions' / '10mila_2026_display_names.json').read_text(encoding='utf-8')
)['relays']


def _table(rows):
    if rows:
        ui.table(columns=[{'name':key, 'label':key, 'field':key, 'sortable':True} for key in rows[0]], rows=[dict(row, _row_id=i) for i,row in enumerate(rows)], row_key='_row_id', pagination=None).classes('w-full')
    else:
        ui.label('Ingen resultater ennå.')


def render_race(get_season, action, view_state, on_solo_lead):
    event = ensure_event(get_season())
    config = event['config']
    rid = view_state.setdefault('event_relay', next(iter(config['relays'])))

    def choose_relay(change):
        view_state['event_relay'] = change.value
        action(lambda: None)

    with ui.row().classes('w-full items-center justify-between gap-3'):
        ui.label(config['facts']['name'] + ' / Konkurranse').classes('text-3xl font-bold')
        ui.select({key: spec['name'] for key, spec in config['relays'].items()}, value=rid,
                  label='Velg stafett', on_change=choose_relay).props('outlined dense').classes('w-64 max-w-full')

    relay = event['relays'][rid]
    names_by_team = _DISPLAY_NAMES.get(rid, {})

    def display_name(row):
        team = row['team']
        if team not in relay['opponents']:
            return row['name']
        return names_by_team.get(team, {}).get(str(row['leg'])) or f"Løper {row['leg']}"

    spec = config['relays'][rid]
    done, total = len(relay['stages']), len(spec['legs'])
    render_ultimate_champion(event, view_state)
    ui.label(f"{spec['name']} | {done}/{total} etapper fullført" + (f' | Neste etappe: {done+1}' if done < total else ' | Ferdig')).classes('text-2xl font-bold')
    if done:
        lead = relay['stages'][-1][0]
        ui.label(f"Leder: {lead['team']} | Samlet løpstid {time_text(lead['total'])}").classes('text-xl')
        if done < total and len(relay['stages'][-1]) > 1 and relay['stages'][-1][1]['behind'] <= 30:
            ui.label('Teten er samlet: de to første lagene er innenfor 30 sekunder i konkurransetid.')
    if not relay['confirmed']:
        ui.label('Gå til 10MILA uttak og bekreft lagene først.')
    def advance():
        def simulate():
            advance_event_stage(get_season(), rid, on_solo_lead)
        action(simulate)
    ui.button('Simuler neste etappe', on_click=advance).set_enabled(relay['confirmed'] and done < total)
    if not done:
        return
    latest_stage = relay['stages'][-1]
    _table([{'Plass':r['rank'], 'Lag':r['team']+(' (NTNUI)' if r['team'] in relay['team_names'] else ''),
             'Totaltid':time_text(r['total']), 'Bak':time_text(r['behind']),
             'Siste etappetid':time_text(r['seconds']), 'Plasser vunnet':r['places_change'],
             'Løper':display_name(r), 'Etappeplass':r['stage_rank']} for r in latest_stage])
    ui.label('Siste etappe').classes('text-xl font-bold')
    for row in latest_stage:
        if row['team'] in relay['team_names']:
            ui.label(row['comment']).classes('text-green-900')
    with ui.expansion('Plasseringsutvikling', value=True).classes('w-full'):
        ui.echart({'tooltip':{'trigger':'axis'}, 'legend':{'data':relay['team_names']},
                   'xAxis':{'type':'category','data':[str(i+1) for i in range(done)],'name':'Etappe'},
                   'yAxis':{'type':'value','inverse':True,'min':1,'minInterval':1,'name':'Plass'},
                   'series':[{'name':team, 'type':'line','data':[next(row['rank'] for row in stage if row['team']==team) for stage in relay['stages']]} for team in relay['team_names']]}).classes('w-full h-72')
    for index, stage in enumerate(relay['stages'], 1):
        with ui.expansion(f'Etappe {index} - etapperesultater').classes('w-full'):
            _table([{'Etappeplass':r['stage_rank'], 'Lag':r['team'], 'Løper':display_name(r), 'Etappetid':time_text(r['seconds']),
                     'Tidstap':time_text(r['loss']), 'Større feil':r['mistakes'], 'Starttype':r['start_type']}
                    for r in sorted(stage, key=lambda row: row['stage_rank'])])
    if done == total:
        for diploma in victory_diplomas(event, rid):
            with ui.card().classes('w-full border-2 border-amber-500'):
                ui.label('Seiersdiplom - ' + diploma['team']).classes('text-2xl font-bold')
                ui.label('Gratulerer med seieren! Seiersmargin: ' + time_text(diploma['margin']))
                ui.button('Last ned diplom', on_click=lambda d=diploma: ui.download(diploma_html(d), f'diplom_{rid}_{d["team"].replace(" ", "_")}.html'))
                ui.label('Diplomet inneholder alle løpere og etapper. Åpne filen for utskrift eller lagring som PDF.')
        ui.label('NTNUI-analyse').classes('text-2xl font-bold')
        ui.label('Forventning er modellens rene etappetider før dagsvariasjon, feil og klyngeløping. Positivt avvik betyr raskere enn denne referansen.')
        for report in relay_analysis(event,rid):
            with ui.card().classes('w-full'):
                ui.label(report['team']).classes('text-xl font-bold')
                ui.label(f"Beste individuelle etappe: {report['best_leg']} ({report['best_runner']}), etappeplass {report['best_stage_rank']}.")
                ui.label(f"Beste avvik fra forventning: etappe {report['surprise_leg']}, {report['surprise_seconds']:+d} sekunder.")
                ui.label(f"Største tidstap: etappe {report['largest_loss_leg']}, {report['largest_loss_seconds']} sekunder. Større feil totalt: {report['major_errors']}.")
                ui.label(f"Samlet avvik fra forventning: {report['performance_seconds']:+d} sekunder. Plasseringer: " + ' -> '.join(map(str,report['places'])))
    ui.button('Last ned konkurranseresultater', on_click=lambda: ui.download(json.dumps(event_results(ensure_event(get_season())),ensure_ascii=False,indent=2).encode('utf-8'),'10mila_2027_resultater.json'))
    ui.label('Resultatene lagres automatisk i sesongen og følger med når sesongen arkiveres.')


def render_ultimate_champion(event, view_state):
    diploma = ultimate_champion_diploma(event)
    if diploma is None:
        return
    with ui.dialog() as dialog, ui.card().classes('w-full max-w-xl border-2 border-amber-500'):
        ui.label('Ultimate Champion!').classes('text-3xl font-bold text-green-900')
        ui.label('Gratulerer! NTNUI har vunnet både dame- og herrestafetten i samme sesong.')
        ui.button('Last ned Ultimate Champion-diplom',
                  on_click=lambda: ui.download(ultimate_champion_html(diploma), 'ultimate_champion.html'))
        ui.label('Åpne diplomet for utskrift eller lagring som PDF.')
        ui.button('Lukk', on_click=dialog.close)
    ui.button('Vis Ultimate Champion-diplom', on_click=dialog.open)
    key = f"ultimate_champion_shown_{event.get('id', '')}_{event.get('seed', '')}"
    if not view_state.get(key):
        view_state[key] = True
        dialog.open()


def advance_event_stage(season, relay_id, on_solo_lead):
    """Shared presentation action for the menu and the competition button."""
    event = ensure_event(season)
    simulate_event_stage(season, event, relay_id)
    if solo_ntnui_leader(event, relay_id):
        on_solo_lead()
