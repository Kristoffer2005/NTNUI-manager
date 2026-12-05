import asyncio
from dataclasses import asdict
from pathlib import Path
import pytest
from nicegui import ui
from nicegui.storage import Storage
from nicegui.testing import user_simulation
from openpyxl import Workbook
from engine import Runner
from engine.incidents import load_incidents


@pytest.mark.asyncio
async def test_kitchen_selection_race_and_resume(tmp_path, monkeypatch):
    armfeldt = next(event for event in load_incidents() if event['id'] == 'armfeldt')
    monkeypatch.setattr('engine.season.load_incidents', lambda: [armfeldt])
    monkeypatch.setenv('NTNUI_DATA_DIR', str(tmp_path))
    monkeypatch.setattr(Storage, 'path', tmp_path / 'nicegui')
    book = Workbook()
    book.active.title = 'Runners'
    book.active.append(['id', 'name', 'o-kjøkken'])
    for kitchen, count in [('A', 4), ('B', 4), ('C', 1)]:
        for i in range(count):
            book.active.append([f'{kitchen}{i}', f'Fiktiv {kitchen}{i}', kitchen])
    book.save(tmp_path / 'runners.xlsx')
    book.close()
    async with user_simulation(main_file=Path(__file__).parents[1] / 'main.py') as user:
        await user.open('/')
        with user:
            tab = next(e for e in user.client.elements.values() if isinstance(e, ui.tab) and e.props['name'] == 'Freidigstafetten')
            tab.tabs.value = 'Freidigstafetten'
        await user.should_see('Løperresultater')
        await user.should_see('Når du velger O-kjøkken, viser listen bare løperne fra det kjøkkenet.')
        with user:
            profile = next(iter(user.find(marker='freidig-history-runner').elements))
            assert set(profile.options) == {f'{kitchen}{index}' for kitchen in ('A', 'B') for index in range(4)}
            selector = next(e for e in user.find(ui.select).elements if e.props.get('label') == 'Ditt o-kjøkken')
            selector.value = 'A'
        await asyncio.sleep(.1)
        user.find(kind=ui.button, content='Velg o-kjøkken').click()
        await user.should_see('Listen viser bare løpere fra «A».')
        await user.should_see(armfeldt['text'].replace('{kitchen}', 'A'))
        await user.open('/')
        with user:
            tab = next(e for e in user.client.elements.values()
                       if isinstance(e, ui.tab) and e.props['name'] == 'Freidigstafetten')
            tab.tabs.value = 'Freidigstafetten'
        await user.should_see(marker='freidig-incident-decline')
        user.find(kind=ui.button, content='Bekreft laguttak').click()
        await user.should_see('Velg tre forskjellige aktive løpere fra ditt o-kjøkken.')
        assert not user.notify.contains('Laguttaket er bekreftet.')
        with user:
            profile = next(iter(user.find(marker='freidig-history-runner').elements))
            assert set(profile.options) == {'A0', 'A1', 'A2', 'A3'}
            profile.value = 'A0'
            for i in range(3):
                selector = next(e for e in user.find(ui.select).elements if e.props.get('label') == f'Etappe {i+1}')
                selector.value = f'A{i}'
        user.find(marker='freidig-incident-decline').click()
        await user.should_see(marker='freidig-incident-result')
        user.find(kind=ui.button, content='Bekreft laguttak').click()
        assert user.notify.contains('Laguttaket er bekreftet.')
        await user.should_see(marker='freidig-lineup-confirmed')
        for completed in range(1, 4):
            user.find(kind=ui.button, content='Simuler neste etappe').click()
            await asyncio.sleep(.1)
            with user:
                panels = sorted([e for e in user.client.elements.values() if isinstance(e, ui.expansion) and e.props.get('label', '').startswith('Etappe ')], key=lambda e: e.id)
                assert len(panels) == completed
                assert [panel.value for panel in panels] == [False] * (completed - 1) + [True]
        await user.should_not_see(marker='freidig-incident')
        await user.should_see('Sesongen er ferdig!')
        await user.should_see('av 100 poeng')
        user.find(kind=ui.button, content='Lukk').click()
        await user.should_see('Sluttresultat')
        with user:
            profile = next(iter(user.find(marker='freidig-history-runner').elements))
            assert profile.value == 'A0'
            assert tab.tabs.value == 'Freidigstafetten'
            table = next(e for e in user.client.elements.values() if isinstance(e, ui.table) and any(c['name'] == 'loss' for c in e.columns))
            assert [(row['competition'], row['leg']) for row in table.rows] == [('Freidigstafetten', 1)]
        await user.open('/')
        with user:
            tab = next(e for e in user.client.elements.values() if isinstance(e, ui.tab) and e.props['name'] == 'Freidigstafetten')
            tab.tabs.value = 'Freidigstafetten'
        await user.should_see('Sesongen er ferdig!')
        user.find('replay-from-summary').click()
        await user.should_see('Veien til stafetten')
        await user.should_see('0/5')


@pytest.mark.parametrize(('kitchen', 'name', 'include_runner', 'show_popup'), [
    ('EldOrado', 'Christoffer Ånensen', False, True),
    ('EldOrado', 'Christoffer Ånensen', True, False),
    ('EldOrado', 'Christoffer Aanensen', True, False),
    ('Fiktivt kjøkken', 'Christoffer Ånensen', False, False),
])
@pytest.mark.asyncio
async def test_eldorado_lineup_popup(tmp_path, monkeypatch, kitchen, name, include_runner, show_popup):
    roster = [
        asdict(Runner(str(index), name if index == 0 else f'Fiktiv løper {index}', kitchen=kitchen))
        for index in range(4)
    ]
    monkeypatch.setenv('NTNUI_DATA_DIR', str(tmp_path))
    monkeypatch.setattr(Storage, 'path', tmp_path / 'nicegui')
    monkeypatch.setattr('engine.excel.starting_roster', lambda *_: roster)
    monkeypatch.setattr('engine.season.load_incidents', lambda: [])

    async with user_simulation(main_file=Path(__file__).parents[1] / 'main.py') as user:
        await user.open('/')
        with user:
            tab = next(element for element in user.client.elements.values()
                       if isinstance(element, ui.tab) and element.props['name'] == 'Freidigstafetten')
            tab.tabs.value = 'Freidigstafetten'
            kitchen_select = next(element for element in user.find(ui.select).elements
                                  if element.props.get('label') == 'Ditt o-kjøkken')
            kitchen_select.value = kitchen
        user.find('Velg o-kjøkken', kind=ui.button).click()
        await user.should_see(f'Listen viser bare løpere fra «{kitchen}».')

        user.find('Bekreft laguttak', kind=ui.button).click()
        await user.should_see('Velg tre forskjellige aktive løpere fra ditt o-kjøkken.')
        await user.should_not_see('Eldorados julejakt')

        chosen = ('0', '1', '2') if include_runner else ('1', '2', '3')
        with user:
            for number, runner_id in enumerate(chosen, 1):
                select = next(element for element in user.find(ui.select).elements
                              if element.props.get('label') == f'Etappe {number}')
                select.value = runner_id
        user.find('Bekreft laguttak', kind=ui.button).click()
        await user.should_see(marker='freidig-lineup-confirmed')
        if show_popup:
            await user.should_see('Eldorados julejakt')
            await user.should_see('Dette er det riktige uttaket ja')
            with user:
                popup = next(element for element in user.client.elements.values()
                             if isinstance(element, ui.dialog) and element.value)
            user.find('Lukk', kind=ui.button).click()
            assert not popup.value
        else:
            await user.should_not_see('Eldorados julejakt')
