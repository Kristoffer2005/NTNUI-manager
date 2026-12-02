"""Manual 10MILA lineups alongside the observed trial results."""
from nicegui import ui
from engine.analysis import time_text, trial_placements
from engine.competition import configure_teams, ensure_event
from engine.competition_analysis import runner_results
from engine.competition_selection import assign_runner, confirm_event_lineup, draft_lineup, selection_report
from .trial_table import placement_table


def render_selection(get_season, action, view_state):
    season = get_season()
    event = ensure_event(season)
    config = event['config']
    rid = view_state.setdefault('event_relay', next(iter(config['relays'])))
    spec = config['relays'][rid]
    relay = event['relays'][rid]
    legs = spec['legs']
    team_names = relay['team_names']
    locked = bool(relay['stages'])
    categories = spec['eligible_categories']
    runners = {r['id']: r for r in event['runners'] if r['active']
               and r['club'] == config['rules']['club'] and (not categories or r['category'] in categories)}
    names = {r['id']: r['name'] for r in event['runners']}
    placements = {row['id']: row for row in trial_placements(season)}
    targets = view_state.setdefault('selection_targets', {})
    team, index = targets.get(rid, (team_names[0], 0))
    if team not in team_names or not 0 <= index < len(legs):
        team, index = team_names[0], 0

    def current_event():
        return ensure_event(get_season())

    def mutate(function, *, refresh=True):
        action(lambda: function(current_event()), refresh=refresh)

    def choose_relay(change):
        view_state['event_relay'] = change.value
        action(lambda: None)

    def select_leg(next_team, next_index):
        nonlocal team, index
        team_changed = team != next_team
        team, index = next_team, next_index
        targets[rid] = (team, index)
        update_lineup()
        if team_changed:
            render_status.refresh()
        if not locked:
            update_assignment_target()

    def candidate_rows(draft):
        assignments = {}
        for name, lineup in draft.items():
            for position, runner_id in enumerate(lineup):
                if runner_id is not None:
                    assignments.setdefault(runner_id, []).append(f"{name} · Etappe {legs[position]['number']}")
        return [
            {'id': runner_id, 'name': runner['name'], 'category': runner['category'],
             **placements.get(runner_id, {}), 'assignment': ', '.join(assignments.get(runner_id, []))}
            for runner_id, runner in runners.items()
        ]

    def update_assignment_target():
        current = draft_lineup(current_event(), rid)[team][index]
        leg = legs[index]
        fork = 'Gaflet' if leg['forked'] else 'Ugaflet'
        target.set_text(f"{team} · Etappe {leg['number']} · {leg['minutes']} min · {fork}")
        remove_button.set_enabled(current is not None)

    def change(runner_id):
        def apply(current):
            if runner_id is not None:
                draft = draft_lineup(current, rid)
                if draft[team][index] == runner_id:
                    return
                if runner_id not in runners or any(runner_id in lineup for lineup in draft.values()):
                    raise ValueError('Velg en kvalifisert løper som ikke allerede er satt opp i denne stafetten.')
            assign_runner(current, rid, team, index, runner_id)

        mutate(apply, refresh=False)
        candidates.rows = candidate_rows(draft_lineup(current_event(), rid))
        update_assignment_target()
        update_lineup()
        render_status.refresh()

    def choose_runner(message):
        change(message.args)

    def confirm(current):
        warnings = confirm_event_lineup(get_season(), current, rid, draft_lineup(current, rid))
        message = f"Laguttaket for {spec['name']} er bekreftet."
        if warnings:
            message += ' Dobbel deltakelse må avklares før berørt etappe.'
        ui.notify(message, type='warning' if warnings else 'positive')

    def update_lineup():
        lineup = draft_lineup(current_event(), rid)[team]
        for position, (button, label) in enumerate(leg_rows):
            active = position == index
            button.props(f'aria-pressed={str(active).lower()}')
            button.classes(add='bg-green-100 text-green-950' if active else 'text-gray-800',
                           remove='text-gray-800' if active else 'bg-green-100 text-green-950')
            label.set_text(names.get(lineup[position], 'Velg løper'))

    @ui.refreshable
    def render_status():
        current = current_event()
        draft = draft_lineup(current, rid)
        filled = sum(runner_id is not None for runner_id in draft[team])
        ui.label(f'{filled} av {len(legs)} etapper fylt').classes('text-sm font-medium')
        report = selection_report(get_season(), current, rid, draft)
        if locked:
            ui.label('Uttaket er låst etter stafettstart.').classes('text-sm text-gray-600')
        elif current['relays'][rid]['confirmed']:
            ui.label('Laguttaket er bekreftet.').props('role=status').classes(
                'w-full rounded-lg bg-green-100 px-3 py-2 font-semibold text-green-950'
            ).mark('10mila-lineup-confirmed')
        else:
            if not report['errors']:
                ui.label('Uttaket er klart til bekreftelse.').classes('text-sm text-green-800')
            ui.button('Bekreft 10MILA-uttaket', on_click=lambda: mutate(confirm)).props(
                'unelevated no-caps'
            ).classes('w-full').set_enabled(not report['errors'])
        if report['errors'] or report['warnings']:
            label = 'Det som gjenstår' if report['errors'] else 'Merknader til uttaket'
            with ui.expansion(label).props('dense').classes('w-full text-sm'):
                for error in report['errors']:
                    ui.label(error).classes('text-red-800')
                for warning in report['warnings']:
                    ui.label(warning).classes('text-amber-900')

    def open_details(message):
        runner_id = message.args
        if runner_id not in runners:
            return
        rows = runner_results(get_season(), current_event(), runner_id)
        with ui.dialog() as dialog, ui.card().classes('w-full max-w-xl'):
            ui.label(names[runner_id]).classes('text-xl font-semibold')
            if rows:
                fields = [('competition', 'Løp'), ('leg', 'Etappe'), ('rank', 'Plass'),
                          ('seconds', 'Tid'), ('loss', 'Tidstap')]
                columns = [{'name': field, 'field': field, 'label': label,
                            'align': 'left' if field == 'competition' else 'right'} for field, label in fields]
                ui.table(columns=columns, row_key='index', rows=[
                    dict(row, index=i, leg=row['leg'] or '–',
                         seconds=time_text(row['seconds']), loss=time_text(row['loss']))
                    for i, row in enumerate(rows)
                ]).props('flat dense').classes('w-full')
            else:
                ui.label('Løperen har ingen resultater ennå.')
            ui.button('Lukk', on_click=dialog.close).props('flat no-caps')
        dialog.on('hide', dialog.delete)
        dialog.open()

    ui.label(config['facts']['name'] + ' / Laguttak').classes('text-3xl font-bold')
    with ui.row().classes('w-full items-center gap-3'):
        ui.select({key: value['name'] for key, value in config['relays'].items()}, value=rid,
                  label='Velg stafett', on_change=choose_relay).props('outlined dense').classes('w-64 max-w-full')
        ui.label(f'{len(runners)} kvalifiserte løpere · {len(legs)} løpere per lag').classes('text-sm text-gray-600')

    with ui.element('div').classes('grid w-full grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(245px,1fr)_minmax(0,2.4fr)]'):
        with ui.card().props('flat bordered').classes('w-full min-w-0 gap-3'):
            ui.label('Etapper').classes('text-lg font-semibold')
            if len(team_names) > 1:
                ui.select(team_names, value=team, label='Velg lag',
                          on_change=lambda e: select_leg(e.value, 0)).props('outlined dense').classes('w-full')
            else:
                ui.label(team).classes('text-sm font-medium text-gray-600')
            leg_rows = []
            with ui.column().classes('w-full gap-1'):
                for position, leg in enumerate(legs):
                    button = ui.button(on_click=lambda p=position: select_leg(team, p)).props(
                        'flat no-caps'
                    ).classes('w-full rounded-lg px-3 py-1 text-left').mark(f'selection-leg-{position}')
                    with button, ui.row().classes('w-full items-center justify-between gap-x-2 gap-y-0'):
                        with ui.column().classes('gap-0 items-start'):
                            ui.label(f"Etappe {leg['number']} · {leg['km']} km · {leg['light']}").classes('font-medium')
                            label = ui.label().classes('text-sm text-gray-600')
                        if leg['pursuit']:
                            ui.label('Jaktstart').classes('text-xs text-gray-600')
                    leg_rows.append((button, label))
            update_lineup()
            ui.separator()
            render_status()
            with ui.expansion('Administrer lag', icon='settings').props('dense').classes('w-full'):
                count = ui.number('Antall NTNUI-lag', value=len(team_names), min=1,
                                  max=max(1, len(runners) // len(legs)), precision=0).props('dense').classes('w-full')
                count.set_enabled(not locked)
                ui.button('Bruk antall lag', on_click=lambda: mutate(
                    lambda current: configure_teams(current, rid, count.value)
                )).props('flat no-caps').set_enabled(not locked)
        with ui.card().props('flat bordered').classes('w-full min-w-0 gap-3'):
            with ui.row().classes('w-full flex-wrap items-center justify-between gap-2'):
                ui.label('Uttaksresultater').classes('text-lg font-semibold')
                search = ui.input(placeholder='Søk etter løper').props(
                    'outlined dense clearable aria-label="Søk etter løper"'
                ).classes('w-full sm:w-56').mark('selection-search')
            message = ('Plassering i egen klasse. Gjennomsnittet bruker løp med resultat.' if season['races']
                       else 'Resultatene vises her etter første uttaksløp.')
            ui.label(message).classes('text-sm text-gray-600')
            if not locked:
                with ui.row().classes('w-full flex-wrap items-center justify-between gap-2 rounded-lg bg-gray-50 p-2'):
                    target = ui.label().classes('text-sm font-semibold')
                    remove_button = ui.button('Fjern løper', on_click=lambda: change(None)).props('flat no-caps')
            candidates = placement_table(
                season['races'], candidate_rows(draft_lineup(event, rid)),
                show_category=len({r['category'] for r in runners.values()}) > 1,
                extra_columns=({'name': 'assignment', 'label': 'Satt opp', 'field': 'assignment',
                                'align': 'left', 'sortable': True},),
            ).props('flat dense separator=horizontal no-data-label="Ingen kvalifiserte løpere" '
                    'no-results-label="Ingen løpere passer søket" rows-per-page-label="Løpere per side"').mark('selection-candidates')
            search.bind_value_to(candidates, 'filter', forward=lambda value: value or '')
            if not locked:
                candidates.on('rowClick', choose_runner, js_handler='(_, row) => emit(row.id)')
                update_assignment_target()
            with candidates.add_slot('body-cell-name'), candidates.cell('name'):
                with ui.row().classes('items-center flex-nowrap gap-1'):
                    if not locked:
                        ui.button().props('flat dense no-caps :label=props.value').mark(
                            'selection-runner'
                        ).on('click.stop', choose_runner, js_handler='() => emit(props.row.id)')
                    details_props = (
                        ':label=props.value' if locked
                        else 'aria-label="Vis løperresultater" title="Vis løperresultater"'
                    )
                    ui.button(icon=None if locked else 'list_alt').props(
                        f'flat dense no-caps {details_props}'
                    ).mark('selection-runner-details').on(
                        'click.stop', open_details, js_handler='() => emit(props.row.id)'
                    )
