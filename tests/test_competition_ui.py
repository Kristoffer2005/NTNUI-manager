"""Exercise the actual NiceGUI callbacks using an isolated data directory."""
import asyncio
import json
from contextlib import closing
from pathlib import Path
import sqlite3

import pytest
from nicegui import ui
from nicegui.storage import Storage
from nicegui.testing import user_simulation
from engine import Store
from engine.trials import load_trials


@pytest.mark.asyncio
async def test_manual_ui_full_event_and_resume(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv('NTNUI_DATA_DIR', str(tmp_path))
    monkeypatch.setattr(Storage, 'path', tmp_path / 'nicegui')
    project = Path(__file__).parents[1]
    display_names = json.loads((project / 'competitions' / '10mila_2026_display_names.json').read_text(encoding='utf-8'))['relays']
    async with user_simulation(main_file=project / 'main.py') as user:
        await user.open('/')
        with user:
            dialogs=[e for e in user.client.elements.values() if isinstance(e,ui.dialog) and e.props.get('persistent')]
            assert len(dialogs)==1
            assert dialogs[0].props.get('no-esc-dismiss')
            assert dialogs[0].props.get('no-backdrop-dismiss')
            dialogs[0].open()
            gif = next(element for element in dialogs[0].descendants() if element.tag == 'img')
        await user.should_see('ensäm i tet')
        asset = await user.http_client.get(gif.props['src'])
        assert asset.status_code == 200
        assert asset.headers['content-type'] == 'image/gif'
        assert asset.content.startswith(b'GIF89a')
        user.find('av med buksa',kind=ui.button).click()
        assert not dialogs[0].value
        with user:
            tabs = [element for element in user.client.elements.values() if isinstance(element,ui.tab)]
            assert not any(t.props['name'] in ('Stafettuttak', 'Stafettsimulering', 'Administrasjon') for t in tabs)
            assert not any(isinstance(element, ui.tab_panel) and element.props['name'] == 'Administrasjon'
                           for element in user.client.elements.values())
            button = next(iter(user.find(marker='next-event').elements))
            assert button.parent_slot.parent is tabs[0].parent_slot.parent.parent_slot.parent
            trials = next(tab for tab in tabs if tab.props['name'].startswith('Uttak'))
            trials.tabs.value = trials.props['name']
        for i in range(5):
            user.find(marker='next-event').click()
            await asyncio.sleep(.1)
            await user.should_see(load_trials()[i]['name'])
            with user:
                dialog = next(e for e in user.client.elements.values() if isinstance(e, ui.dialog) and e.value)
                choice = next(e for e in dialog.descendants() if isinstance(e, ui.button))
                user.find(marker=choice._markers[0], kind=ui.button).click()
            await asyncio.sleep(.1)
            user.find(marker='incident-result-close').click()
        database = Store(tmp_path / 'game.sqlite3')
        with closing(sqlite3.connect(database.path)) as connection:
            key = connection.execute("SELECT key FROM state WHERE key LIKE 'player:%'").fetchone()[0]
        for rid, size, ids in [('women',7,[str(i) for i in range(1,15,2)]),('men',10,[str(i) for i in range(2,21,2)])]:
            user.find(marker='next-event').click()
            await asyncio.sleep(0)  # Let the pending navigation refresh rebuild the selection view.
            await user.should_see('10MILA 2027 / Laguttak')
            await user.should_see(f'{size} løpere per lag')
            with user:
                table = next(iter(user.find(marker='selection-candidates').elements))
                search = next(iter(user.find(marker='selection-search').elements))
                assert {row['category'] for row in table.rows} == {'dame' if rid == 'women' else 'herre'}
                assert [column['name'] for column in table.columns if column['name'].startswith('race_')] == [
                    f'race_{i}' for i in range(1, 6)
                ]
                assert all(column['sortable'] for column in table.columns)
                table.pagination = dict(table.pagination, sortBy='race_3', descending=True)
            for index, runner_id in enumerate(ids):
                user.find(marker=f'selection-leg-{index}').click()
                with user:
                    row = next(row for row in table.rows if row['id'] == runner_id)
                    search.value = row['name']
                    if index % 2:
                        source = table
                        event_type = 'rowClick'
                    else:
                        source = next(iter(user.find(marker='selection-runner').elements))
                        event_type = 'click.stop'
                    listener = next(listener for listener in source._event_listeners.values()
                                    if listener.type == event_type and listener.js_handler)
                    source._handle_event({'listener_id': listener.id, 'args': runner_id})
                await user.should_see(f'{index + 1} av {size} etapper fylt')
                with user:
                    confirm = next(iter(user.find('Bekreft 10MILA-uttaket', kind=ui.button).elements))
                    assert confirm.enabled == (index == size - 1)
                assert next(row for row in table.rows if row['id'] == runner_id)['assignment'].endswith(f'Etappe {index+1}')
                assert table.filter == search.value
                assert table.pagination['sortBy'] == 'race_3'
                assert table.pagination['descending']
            if rid == 'women':
                with user:
                    detail_button = next(iter(user.find(marker='selection-runner-details').elements))
                    listener = next(listener for listener in detail_button._event_listeners.values()
                                    if listener.type == 'click.stop' and listener.js_handler)
                    detail_button._handle_event({'listener_id': listener.id, 'args': ids[-1]})
                    detail = next(element for element in user.client.elements.values()
                                  if isinstance(element, ui.dialog) and element.value)
                    detail_table = next(element for element in detail.descendants() if isinstance(element, ui.table))
                    assert [row['competition'] for row in detail_table.rows] == [race['name'] for race in load_trials()]
                user.find('Lukk', kind=ui.button).click()
            await user.should_see('Uttaket er klart til bekreftelse.')
            user.find('Bekreft 10MILA-uttaket').click()
            await user.should_see(marker='10mila-lineup-confirmed')
            relay_name = 'Damkavlen' if rid == 'women' else 'Herrekavlen'
            assert user.notify.contains(f'Laguttaket for {relay_name} er bekreftet.')
            await asyncio.sleep(.1)
            for index in range(size):
                user.find(marker='next-event').click()
                await user.should_see(f'{index+1}/{size} etapper fullført')
                relay = database.get(key)['season']['events']['10mila_2027']['relays'][rid]
                expected_names = {}
                for row in relay['stages'][index]:
                    team = row['team']
                    if team in relay['team_names']:
                        expected_names[team] = row['name']
                    else:
                        assert row['name'] == f'{team} fiktiv løper {index + 1}'
                        name = display_names[rid].get(team, {}).get(str(index + 1))
                        expected_names[team] = name or f'Løper {index + 1}'
                with user:
                    results = next(element for element in user.client.elements.values()
                                   if isinstance(element, ui.table)
                                   and any(column['name'] == 'Totaltid' for column in element.columns))
                    assert results.pagination['rowsPerPage'] == 0
                    assert results.props['hide-pagination']
                    assert [column['name'] for column in results.columns[-2:]] == ['Løper', 'Etappeplass']
                    assert [(row['Løper'], row['Etappeplass']) for row in results.rows] == [
                        (expected_names[row['team']], row['stage_rank']) for row in relay['stages'][index]
                    ]
                    details = next(element for element in user.client.elements.values()
                                   if isinstance(element, ui.expansion)
                                   and element.props.get('label') == f'Etappe {index + 1} - etapperesultater')
                    detail_table = next(element for element in details.descendants() if isinstance(element, ui.table))
                    assert detail_table.pagination['rowsPerPage'] == 0
                    assert detail_table.props['hide-pagination']
                    assert {row['Lag']: row['Løper'] for row in detail_table.rows} == expected_names
            await user.should_see('NTNUI-analyse')
        state=database.get(key)
        event=state['season']['events']['10mila_2027']
        assert len(event['relays']['women']['stages']) == 7
        assert len(event['relays']['men']['stages']) == 10
        # Saves made before removal may retain standard-relay fields.
        state['season'].update(legs=[{}], stages=[], confirmed=True, lineup={}, team_names=['NTNUI 1'])
        database.put(key, state)
        await user.open('/')
        with user:
            assert not next(iter(user.find(marker='next-event').elements)).enabled
        user.find('10MILA konkurranse',kind=ui.tab).click()
        await user.should_see('7/7 etapper fullført')
        await user.should_not_see('Ekvidistanse')
        await user.should_not_see('Forventet avslutning')
        await user.should_see('Siste etappe')
        await user.should_not_see(marker='latest-stage-runner')
        with user:
            race_panel = next(element for element in user.client.elements.values()
                              if isinstance(element, ui.tab_panel) and element.props['name'] == '10MILA konkurranse')
            assert not {'Faktisk målgang', 'Start', 'Mål'} & {
                column['name'] for element in race_panel.descendants() if isinstance(element, ui.table)
                for column in element.columns
            }

    assert not [record for record in caplog.records if record.levelname == 'ERROR']
