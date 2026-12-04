from pathlib import Path
import os
from nicegui import app, ui
from secrets import token_urlsafe
from engine.storage import PlayerStore
from engine import Store, simulate_trial, time_text
from engine.analysis import trial_placements
from engine.season import replay_season, season_score
from engine.trials import trial_schedule, trial_results_by_category
from engine.competition import ensure_event
from presentation.competition import render_race, advance_event_stage
from presentation.dashboard import render_dashboard
from presentation.tiomila_soundtrack import TiomilaSoundtrack, unlock_six_team_song
from presentation.selection import render_selection
from presentation.trial_table import placement_table
from presentation.incidents import render_incident, render_incident_history
from engine.incidents import pending_incident
from presentation.navigation import next_step
from presentation.freidig import render_freidig
from engine.freidig import prepare_freidig_incident, simulate_freidig_stage

project_directory = Path(__file__).resolve().parent
presentation_directory = project_directory / 'presentation'
is_render = os.environ.get('RENDER') == 'true'
private_roster_path = Path('/etc/secrets/runners.xlsx.b64') if is_render else None
app.add_static_file(url_path='/assets/dashboard-cover.jpg',
                    local_file=presentation_directory / 'assets' / 'dashboard-cover.jpg')
solo_lead_gif = app.add_static_file(url_path='/assets/NilsTveiteGif.gif',
                                    local_file=presentation_directory / 'assets' / 'NilsTveiteGif.gif')
default_track = app.add_media_file(url_path='/assets/awesomeness.wav',
                                   local_file=presentation_directory / 'assets' / 'awesomeness.wav')
lead_track = app.add_media_file(url_path='/assets/ensam-i-taet.mp3',
                                local_file=presentation_directory / 'assets' / 'ensam-i-taet.mp3')
chase_tracks = [
    app.add_media_file(url_path=f'/assets/{name}', local_file=presentation_directory / 'assets' / name)
    for name in ('disstrack-nr1.mp3', 'nr3.mp3')
]
six_team_track = app.add_media_file(url_path='/assets/ntnui-sjettelaget.wav',
                                    local_file=presentation_directory / 'assets' / 'ntnui-sjettelaget.wav')
perfect_season_clip = app.add_media_file(url_path='/assets/wow-100-poeng.mp4',
                                        local_file=presentation_directory / 'assets' / 'wow-100-poeng.mp4')

data_directory = Path(os.environ.get('NTNUI_DATA_DIR', project_directory / 'data'))
database = Store(data_directory / 'game.sqlite3')
storage_secret = database.get('storage_secret')
if storage_secret is None:
    storage_secret = token_urlsafe(32)
    database.put('storage_secret', storage_secret)


@ui.page('/')
def index():
    # NiceGUI's signed cookie identifies the browser, never a URL parameter.
    try:
        store = PlayerStore(database, app.storage.browser['id'], private_roster_path=private_roster_path)
    except ValueError as error:
        ui.label('Startdatasettet kunne ikke leses. Rett Excel-filen og last siden på nytt.')
        ui.label(str(error))
        return
    season = store.get('season')
    ui_state = {'tab': 'Dashboard'}

    def reset_game():
        nonlocal season
        store.reset()
        season = store.get('season')
        ui_state['tab'] = 'Dashboard'
        reset_dialog.close()
        ui.notify('Spillet ditt er satt tilbake til start.')

    with ui.dialog() as reset_dialog, ui.card():
        ui.label('Nullstille ditt spill?')
        ui.label('Ditt spill nullstilles med det gjeldende startdatasettet. Dine resultater, laguttak, arkiv og løperendringer slettes. Andre spillere berøres ikke.')
        with ui.row():
            ui.button('Avbryt', on_click=reset_dialog.close)
            ui.button('Nullstill mitt spill', on_click=lambda: action(reset_game), color='negative')

    with ui.dialog().props('persistent no-esc-dismiss no-backdrop-dismiss') as solo_dialog, ui.card().classes('w-full max-w-sm'):
        ui.label('ensäm i tet').classes('text-3xl font-bold')
        ui.element('img').props(
            f'src="{solo_lead_gif}" alt="Orienteringsløper i tet" width=360 height=202'
        ).classes('w-full h-auto rounded-lg')
        ui.button('av med buksa', on_click=solo_dialog.close)

    def save():
        tiomila = season.get('events', {}).get('10mila_2027')
        if tiomila is not None:
            unlock_six_team_song(tiomila)
        store.put('season', season)


    def action(function, refresh=True):
        nonlocal season
        try:
            season = store.get('season')
            function()
            save()
            if refresh:
                content.refresh()
        except (ValueError, TypeError, KeyError) as error:
            ui.notify(str(error), type='negative')


    def replay(tab='Uttaksløp'):
        nonlocal season
        updated = replay_season(season, store.get('roster'))
        archive = store.get('archive', [])
        archive.append(season)
        store.put('archive', archive)
        season = updated
        ui_state['tab'] = tab
        ui.notify('Ny sesong er klar! Den forrige er lagret i arkivet.')


    def next_event():
        step = next_step(season, ui_state)
        if step['enabled']:
            ui_state['tab'] = step['tab']
            if step['relay'] is not None:
                ui_state['event_relay'] = step['relay']
            if step['kind'] == 'trial':
                simulate_trial(season)
            elif step['kind'] == 'stage':
                advance_event_stage(season, step['relay'], solo_dialog.open)
            elif step['kind'] == 'freidig_stage':
                simulate_freidig_stage(season)


    def table(rows):
        if not rows:
            ui.label('Ingen resultater ennå.')
            return
        ui.table(columns=[{'name': k, 'label': k, 'field': k, 'sortable': True} for k in rows[0]], rows=rows, pagination=20).classes('w-full')


    def results(rows):
        table([{'Plass': r['rank'], 'Navn': r['name'], 'Tid': time_text(r['seconds']), 'Bak': '+'+time_text(r['behind']), 'Feil': r['mistakes'], 'Tidstap': time_text(r['loss'])} for r in rows])


    @ui.refreshable
    def content():
        nonlocal season
        season = store.get('season')
        needs_save = prepare_freidig_incident(season)
        if '10mila_2027' not in season.get('events', {}):
            ensure_event(season)
            needs_save = True
        tiomila = season['events']['10mila_2027']
        if unlock_six_team_song(tiomila) or needs_save:
            save()
        soundtrack.update_race(tiomila)
        with ui.column().classes('w-full max-w-7xl mx-auto p-5 gap-5'):
            step = next_step(season, ui_state)
            with ui.row().classes('w-full items-center flex-nowrap gap-2'):
                ui.button('Neste hendelse', icon='arrow_forward', on_click=lambda: action(next_event)).props('dense no-caps unelevated size=sm').classes('shrink-0').mark('next-event').set_enabled(step['enabled']).tooltip(step['text'])
                with ui.tabs().classes('min-w-0 flex-1').props('align=left').bind_value(ui_state, 'tab') as tabs:
                    for name in ['Dashboard', 'Uttaksløp', '10MILA uttak', '10MILA konkurranse', 'Freidigstafetten']:
                        ui.tab(name)
            with ui.tab_panels(tabs, value=ui_state['tab']).classes('w-full bg-transparent'):
                with ui.tab_panel('Dashboard').classes('dashboard-panel'):
                    render_dashboard(season, step, on_next=lambda: action(next_event),
                                     on_replay=lambda: action(replay), on_reset=reset_dialog.open)
                with ui.tab_panel('Uttaksløp'):
                    ui.button('Simuler neste uttaksløp', on_click=lambda: action(lambda: simulate_trial(season))).set_enabled(len(season['races'])<len(trial_schedule(season)) and not pending_incident(season))
                    render_incident_history(season)
                    for race in season['races']:
                        with ui.expansion(f"{race['name']} · runde {race['round']} · {race['terrain']} · {race['km']} km", value=race is season['races'][-1]).classes('w-full'):
                            for category, rows in sorted(trial_results_by_category(race, season['runners']).items()):
                                ui.label({'dame':'Damer','herre':'Herrer'}.get(category,category)).classes('text-xl font-bold')
                                results(rows)
                    ui.label('Plasseringer i uttaksløpene').classes('text-xl font-bold')
                    if season['races']:
                        ui.label('Plassering i egen klasse. Gjennomsnittet regnes av løp der løperen har resultat.')
                        placement_table(season['races'], trial_placements(season))
                    else:
                        ui.label('Ingen resultater ennå.')
                with ui.tab_panel('10MILA uttak'):
                    render_selection(lambda: season, action, ui_state)
                with ui.tab_panel('10MILA konkurranse'):
                    render_race(lambda: season, action, ui_state, solo_dialog.open)
                with ui.tab_panel('Freidigstafetten'):
                    render_freidig(lambda: season, action, ui_state)

        render_incident(lambda: season, action)
        freidig = season.get('freidig')
        if (freidig and len(freidig['stages']) == len(freidig['legs'])
                and ui_state.get('summary_seed') != season['seed']):
            ui_state['summary_seed'] = season['seed']
            score = season_score(season)
            with ui.dialog() as summary, ui.card().classes('w-full max-w-sm'):
                ui.label('Sesongen er ferdig!').classes('text-2xl font-bold')
                ui.label(f'{score} av 100 poeng').classes('text-3xl font-bold')
                if score == 100:
                    celebration = ui.video(perfect_season_clip, autoplay=True).props(
                        'playsinline aria-label="Feiring av 100 poeng"'
                    ).classes('w-full max-h-64 rounded-lg object-contain')
                    summary.on('before-hide', js_handler=f'() => document.getElementById("{celebration.html_id}")?.pause()')
                ui.label('Poengene bygger på hvor mange motstanderlag du slo eller delte plass med i fullførte stafetter.')
                with ui.row():
                    ui.button('Lukk', on_click=summary.close).props('flat')
                    ui.button('Spill på nytt', icon='restart_alt',
                              on_click=lambda: action(lambda: replay('Dashboard'))).mark('replay-from-summary')
            summary.open()

    ui.add_css(presentation_directory / 'dashboard.css')
    ui.colors(primary='#087044', secondary='#b5d94b')
    ui.add_css('body {background:#eef3ef;color:#153c2c} .q-card {border-radius:14px} .q-tab {font-weight:600}')
    with ui.header().classes('items-start flex-nowrap gap-2').style(
        'background: linear-gradient(to bottom, '
        'rgb(0,132,61) 0% 20%, rgb(254,219,0) 20% 40%, '
        'rgb(45,41,38) 40% 60%, rgb(254,219,0) 60% 80%, '
        'rgb(0,132,61) 80% 100%)'
    ):
        with ui.row().classes('min-w-0 flex-1 items-center justify-between gap-2'):
            ui.label('NTNUI / ORIENTERING MANAGER').classes('text-xl font-bold').style('background: rgb(45,41,38); color: white; padding: 4px 10px; border-radius: 4px')
            ui.label('Sportslig ledelse · Lokal sesong').style('background: rgb(45,41,38); color: white; padding: 4px 10px; border-radius: 4px')
        soundtrack = TiomilaSoundtrack(default_track, lead_track, chase_tracks, six_team_track).classes('shrink-0')
    content()


if __name__ == '__main__':
    ui.run(
        title='NTNUI Orientering Manager',
        host='0.0.0.0' if is_render else '127.0.0.1',
        port=int(os.environ.get('PORT', '10000')) if is_render else 8080,
        reload=False,
        storage_secret=storage_secret,
    )
