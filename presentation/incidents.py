"""Popup and qualitative history; numerical effects stay in administration."""
from nicegui import ui
from engine.incidents import pending_incident, resolve_incident


def incident_text(text, incident):
    target_name = incident['target_name']
    text = text.replace('{runner}', target_name)
    if incident['event']['target'] == 'kitchen':
        text = text.replace('{kitchen}', target_name)
    for number, name in enumerate(incident.get('runner_names', []), 1):
        text = text.replace('{runner' + str(number) + '}', name)
    return text


def render_incident(get_season, action):
    incident = pending_incident(get_season())
    if not incident:
        return
    event = incident['event']
    with ui.dialog().props('persistent no-esc-dismiss no-backdrop-dismiss') as dialog, ui.card().classes('w-full max-w-xl'):
        ui.label('Mellom uttaksløpene').classes('text-sm')
        ui.label(incident_text(event['title'], incident)).classes('text-2xl font-bold')
        ui.label(incident['target_name']).classes('font-bold')
        ui.label(incident_text(event['text'], incident))
        for choice in event['choices']:
            def choose(choice_id=choice['id'], after=incident['after_trial']):
                client = dialog.client
                resolved = []
                def apply():
                    resolved.append(resolve_incident(get_season(), after, choice_id))
                    dialog.close()
                    dialog.delete()
                action(apply)
                if resolved:
                    with client:
                        render_incident_result(resolved[0])
            ui.button(incident_text(choice['label'], incident), on_click=choose).classes('w-full').mark(f"incident-{incident['after_trial']}-{choice['id']}")
    dialog.open()



def render_incident_result(entry):
    with ui.dialog() as dialog, ui.card().classes('w-full max-w-xl'):
        ui.label(incident_text(entry['event']['title'], entry)).classes('text-2xl font-bold')
        ui.label(entry['target_name']).classes('font-bold')
        ui.label(incident_text(entry['result'], entry))
        def close():
            dialog.close()
            dialog.delete()
        ui.button('Lukk', on_click=close).mark('incident-result-close')
    dialog.mark('incident-result')
    dialog.open()


def render_incident_history(season):
    history = season.get('incident_history', [])
    if history:
        with ui.expansion('Hendelser og valg').classes('w-full'):
            for entry in history:
                choice = next(c for c in entry['event']['choices'] if c['id'] == entry['choice_id'])
                title = incident_text(entry['event']['title'], entry)
                ui.label(f"Etter løp {entry['after_trial']}: {title} - {entry['target_name']}").classes('font-bold')
                ui.label(incident_text(choice['label'], entry))
                ui.label(incident_text(entry['result'], entry))
