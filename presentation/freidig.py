"""Manual kitchen selection and observed relay results."""
from nicegui import ui
from engine.analysis import time_text
from engine.competition_analysis import runner_results
from engine.freidig import kitchen_rosters, create_freidig, confirm_freidig, resolve_freidig_incident, simulate_freidig_stage
from .incidents import incident_text


def render_freidig(get_season, action, view_state):
    season = get_season()
    groups = kitchen_rosters(season)
    event = season.get('freidig')
    ui.label('Freidigstafetten').classes('text-3xl font-bold')
    if not groups:
        ui.label('Ingen O-kjøkken har tre aktive NTNUI-løpere i denne sesongen.')
        return

    @ui.refreshable
    def preparation():
        relay = get_season().get('freidig')
        incident = relay.get('incident') if relay else None
        if not incident or relay['stages']:
            return
        event = incident['event']
        with ui.card().props('flat bordered').classes('w-full gap-2').mark('freidig-incident'):
            ui.label('Valgfri hendelse før start').classes('text-sm text-gray-600')
            ui.label(incident_text(event['title'], incident)).classes('text-lg font-semibold')
            if 'choice_id' in incident:
                ui.label(incident_text(incident['result'], incident)).mark('freidig-incident-result')
                return
            ui.label(incident_text(event['text'], incident))

            def choose(choice_id):
                action(lambda: resolve_freidig_incident(get_season(), incident, choice_id), refresh=False)
                preparation.refresh()

            for choice in event['choices']:
                ui.button(incident_text(choice['label'], incident),
                          on_click=lambda choice_id=choice['id']: choose(choice_id)).props(
                    'unelevated no-caps'
                ).mark(f"freidig-incident-{choice['id']}")

    preparation()
    with ui.element('div').classes('grid w-full grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(245px,1fr)_minmax(0,2fr)]'):
        with ui.card().props('flat bordered').classes('w-full min-w-0 gap-3'):
            _render_selection(event, get_season, action, groups)
        with ui.card().props('flat bordered').classes('w-full min-w-0 gap-3'):
            _render_history(season, event, groups, view_state)
    if event and event['stages']:
        _render_stage_results(event)


def _render_history(season, event, groups, view_state):
    ui.label('Løperresultater').classes('text-lg font-semibold')
    scope = (f"Listen viser bare løpere fra «{event['kitchen']}»." if event
             else 'Når du velger O-kjøkken, viser listen bare løperne fra det kjøkkenet.')
    ui.label(scope).classes('text-sm text-gray-600')
    runners = groups.get(event['kitchen'], []) if event else [runner for group in groups.values() for runner in group]
    choices = {r['id']: r['name'] for r in sorted(runners, key=lambda r: r['name'].casefold())}
    previous = view_state.get('freidig_history_runner')
    profile = ui.select(choices, value=previous if previous in choices else None,
                        label='Velg løper', with_input=True).props('outlined dense').classes(
        'w-full max-w-sm'
    ).mark('freidig-history-runner')
    empty_results = ui.label('Løperen har ingen resultater ennå.').classes('text-sm text-gray-600')
    fields = [('competition', 'Løp'), ('leg', 'Etappe'), ('rank', 'Plass'),
              ('seconds', 'Tid'), ('loss', 'Tidstap')]
    columns = [{'name': field, 'field': field, 'label': label,
                'align': 'left' if field == 'competition' else 'right'} for field, label in fields]
    table = ui.table(columns=columns, rows=[], row_key='index', pagination=10).props(
        'flat dense separator=horizontal rows-per-page-label="Resultater per side"'
    ).classes('w-full')

    def show_results(runner_id):
        rows = runner_results(season, season.get('events', {}).get('10mila_2027'),
                              runner_id, include_freidig=True) if runner_id is not None else []
        table.rows = [dict(row, index=index, leg=row['leg'] or '–',
                           seconds=time_text(row['seconds']), loss=time_text(row['loss']))
                      for index, row in enumerate(rows)]
        table.set_visibility(bool(rows))
        empty_results.set_visibility(runner_id is not None and not rows)

    def choose_runner(change):
        view_state['freidig_history_runner'] = change.value
        show_results(change.value)

    profile.on_value_change(choose_runner)
    show_results(profile.value)


def _render_selection(event, get_season, action, groups):
    ui.label('Uttak').classes('text-lg font-semibold')
    started = bool(event and event['stages'])
    selected = event['kitchen'] if event and event['kitchen'] in groups else None
    kitchen = ui.select(list(groups), value=selected, label='Ditt o-kjøkken').props(
        'outlined dense'
    ).classes('w-full').set_enabled(not started)
    if not started:
        ui.button('Velg o-kjøkken', on_click=lambda: action(
            lambda: create_freidig(get_season(), kitchen.value)
        )).props('unelevated no-caps')
    if not event:
        return

    ui.separator()
    choices = {r['id']: r['name'] for r in event['runners']
               if r['active'] and r['club'] == 'NTNUI' and r.get('kitchen') == event['kitchen']}
    legs = event['legs']
    lineup = event['lineups'].get(event['kitchen'], [None] * len(legs))
    controls = []
    for index, leg in enumerate(legs):
        with ui.column().classes('w-full gap-1'):
            control = ui.select(choices, value=lineup[index], label=f'Etappe {index + 1}',
                                clearable=True).props('outlined dense').classes('w-full').set_enabled(not started)
            controls.append(control)
            ui.label(f"{leg['km']} km · {leg['minutes']} min referansetid").classes('text-xs text-gray-600')

    def confirm_lineup():
        client = confirm_button.client
        selected_ids = [control.value for control in controls]
        show_popup = False

        def confirm():
            nonlocal show_popup
            season = get_season()
            confirm_freidig(season, selected_ids)
            relay = season['freidig']
            show_popup = relay['kitchen'].casefold() == 'eldorado' and not any(
                runner['id'] in selected_ids
                and ' '.join(runner['name'].split()).casefold().replace('å', 'aa') == 'christoffer aanensen'
                for runner in relay['runners']
            )
            ui.notify('Laguttaket er bekreftet.', type='positive')

        action(confirm)
        if show_popup:
            with client, ui.dialog() as popup, ui.card().classes('w-full max-w-sm'):
                ui.label('Eldorados julejakt').classes('text-2xl font-bold')
                ui.label('Dette er det riktige uttaket ja')
                ui.button('Lukk', on_click=popup.close).props('flat no-caps')
            popup.on('hide', popup.delete)
            popup.open()

    if not started:
        confirm_button = ui.button('Bekreft laguttak', on_click=confirm_lineup).props('unelevated no-caps')
    if event['confirmed']:
        ui.label('Laguttaket er bekreftet.').props('role=status').classes(
            'w-full rounded-lg bg-green-100 px-3 py-2 text-sm font-semibold text-green-950'
        ).mark('freidig-lineup-confirmed')
    completed = len(event['stages'])
    ui.label(f'{completed}/{len(legs)} etapper fullført.').classes('text-sm text-gray-600')
    ui.button('Simuler neste etappe', on_click=lambda: action(
        lambda: simulate_freidig_stage(get_season())
    )).props('no-caps').set_enabled(event['confirmed'] and completed < len(legs))


def _render_stage_results(event):
    ui.label('Etapperesultater').classes('text-lg font-semibold')
    for index, rows in enumerate(event['stages'], 1):
        suffix = ' – Sluttresultat' if index == len(event['legs']) else ''
        with ui.expansion(f'Etappe {index}{suffix}', value=index == len(event['stages'])).classes('w-full'):
            results = [{'Plass': r['rank'], 'O-kjøkken': r['team'], 'Løper': r['name'],
                        'Etappetid': time_text(r['seconds']), 'Totalt': time_text(r['total']),
                        'Bak': time_text(r['behind'])} for r in rows]
            columns = [{'name': key, 'label': key, 'field': key} for key in results[0]]
            ui.table(columns=columns, rows=results, row_key='O-kjøkken').props('flat dense').classes('w-full')
