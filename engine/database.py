from dataclasses import asdict
from .models import Runner, SKILLS
from .randomization import rng

def examples():
    names = ['Ane', 'Birk', 'Celia', 'Dag', 'Eira', 'Finn', 'Guro', 'Håkon', 'Ida', 'Jon', 'Kaja', 'Lars', 'Mina', 'Nils', 'Oda', 'Per', 'Runa', 'Sondre', 'Tuva', 'Vetle']
    return [asdict(Runner(str(i + 1), f'{name} Skogvik', 'dame' if i % 2 == 0 else 'herre', **{k: rng(42, i, k).randint(55, 92) for k in SKILLS})) for i, name in enumerate(names)]


def validate_roster(data):
    if not isinstance(data, list) or not data:
        raise ValueError('JSON må inneholde en ikke-tom liste med løpere.')
    runners = [Runner(**item) for item in data]
    if len({r.id for r in runners}) != len(runners):
        raise ValueError('Løper-ID må være unik.')
    return [asdict(r) for r in runners]
