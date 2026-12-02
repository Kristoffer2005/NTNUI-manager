"""Season overview and controls for the manager dashboard."""
from nicegui import ui

from engine.trials import trial_schedule


def render_dashboard(season, step, *, on_next, on_replay, on_reset):
    event = season['events']['10mila_2027']
    active_runners = sum(runner['active'] and runner['club'] == 'NTNUI' for runner in season['runners'])

    with ui.column().classes('w-full gap-6'):
        with ui.element('section').classes('dashboard-hero'):
            with ui.column().classes('dashboard-hero-content'):
                ui.label('Veien til stafetten').classes('dashboard-title').props('role=heading aria-level=1')
                ui.label(step['text']).classes('dashboard-next-step')
                if step['enabled']:
                    ui.button('Neste hendelse', icon='arrow_forward', color=None, on_click=on_next).props(
                        'unelevated no-caps'
                    ).classes('dashboard-next-button').mark('dashboard-next-event')

        with ui.element('section').classes('w-full'):
            ui.label('Sesongfremdrift').classes('dashboard-section-title').props('role=heading aria-level=2')
            with ui.element('div').classes('dashboard-progress-grid'):
                _progress_card('Uttaksløp', 'timer', len(season['races']), len(trial_schedule(season)), 'løp fullført')
                for relay_id, specification in event['config']['relays'].items():
                    completed = len(event['relays'][relay_id]['stages'])
                    _progress_card(specification['name'], 'flag', completed, len(specification['legs']), 'etapper fullført')

        with ui.card().props('flat bordered').classes('dashboard-season-card'):
            with ui.row().classes('dashboard-season-metrics'):
                for label, value in [('Tilgjengelige løpere', active_runners), ('Sesongseed', season['seed'])]:
                    with ui.column().classes('gap-0'):
                        ui.label(label).classes('dashboard-muted')
                        ui.label(str(value)).classes('dashboard-metric')
            with ui.column().classes('dashboard-season-controls'):
                with ui.row().classes('items-center gap-2'):
                    ui.button('Spill på nytt', icon='restart_alt', on_click=on_replay).props('outline no-caps')
                    ui.button('Nullstill mitt spill', icon='settings_backup_restore', color='grey-8',
                              on_click=on_reset).props('flat no-caps')
                ui.label('Forrige sesong arkiveres når du spiller på nytt.').classes('dashboard-muted')


def _progress_card(title, icon, completed, total, unit):
    with ui.card().props('flat bordered').classes('dashboard-progress-card'):
        with ui.row().classes('items-center gap-3'):
            ui.icon(icon).classes('dashboard-card-icon').props('aria-hidden=true')
            ui.label(title).classes('dashboard-card-title')
        with ui.row().classes('items-baseline gap-2'):
            ui.label(f'{completed}/{total}').classes('dashboard-count')
            ui.label(unit).classes('dashboard-muted')
        ui.linear_progress(completed / total if total else 0, size='6px', show_value=False).props(
            f'rounded track-color=grey-4 aria-label="Fremdrift for {title}"'
        )
