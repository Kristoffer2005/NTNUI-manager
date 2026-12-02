"""Next season action: simulate trials/stages or navigate to manual selection."""
from engine.trials import trial_schedule
from engine.incidents import pending_incident
from engine.freidig import kitchen_rosters


def next_step(season, view_state):
    def step(tab, text, relay=None, enabled=True, kind=None):
        return {'tab': tab, 'text': text, 'relay': relay, 'enabled': enabled, 'kind': kind}
    if pending_incident(season):
        return step('Uttaksløp', 'Svar på hendelsen før du fortsetter.', enabled=False)
    schedule = trial_schedule(season)
    if len(season['races']) < len(schedule):
        course = schedule[len(season['races'])]
        return step('Uttaksløp', 'Neste uttaksløp: ' + course['name'], kind='trial')
    event = season.get('events', {}).get('10mila_2027')
    if event:
        for rid, spec in event['config']['relays'].items():
            relay = event['relays'][rid]
            if len(relay['stages']) >= len(spec['legs']):
                continue
            if not relay['confirmed']:
                return step('10MILA uttak', 'Velg og bekreft lag: ' + spec['name'], rid)
            return step('10MILA konkurranse', f"{spec['name']}: etappe {len(relay['stages']) + 1}.", rid, kind='stage')
    freidig = season.get('freidig')
    if freidig and freidig['confirmed']:
        completed = len(freidig['stages'])
        if completed < len(freidig['legs']):
            return step('Freidigstafetten', f'Freidigstafetten: etappe {completed + 1}.', kind='freidig_stage')
    elif kitchen_rosters(season):
        instruction = 'Velg og bekreft lag.' if freidig else 'Velg O-kjøkken.'
        return step('Freidigstafetten', f'Freidigstafetten: {instruction}')
    return step('Dashboard', 'Sesongen er ferdig. Du kan se resultatene eller starte på nytt.', enabled=False)
