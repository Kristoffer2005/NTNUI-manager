"""Exercise saved incident popup callbacks, including page reload."""
import asyncio
from contextlib import closing
from pathlib import Path
import sqlite3
import pytest
from nicegui import ui
from nicegui.storage import Storage
from nicegui.testing import user_simulation
from engine import Store
from engine.incidents import LIMITS, load_incidents
from engine.trials import load_trials


@pytest.mark.parametrize('event_filter', [None, 'pair', 'linjeforening'])
@pytest.mark.asyncio
async def test_incident_popup_persists_and_applies_once(tmp_path, monkeypatch, caplog, event_filter):
    if event_filter:
        pool = [event for event in load_incidents() if event_filter in (event['id'], event['target'])]
        monkeypatch.setattr('engine.season.load_incidents', lambda: pool)
    monkeypatch.setenv('NTNUI_DATA_DIR',str(tmp_path))
    monkeypatch.setattr(Storage,'path',tmp_path/'nicegui')
    async with user_simulation(main_file=Path(__file__).parents[1]/'main.py') as user:
        await user.open('/')
        def state():
            with closing(sqlite3.connect(tmp_path/'game.sqlite3')) as connection:
                key=connection.execute("SELECT key FROM state WHERE key LIKE 'player:%'").fetchone()[0]
            return Store(tmp_path/'game.sqlite3').get(key)['season']
        with user:
            tab=next(e for e in user.client.elements.values() if isinstance(e,ui.tab) and e.props['name'].startswith('Uttak'))
            tab.tabs.value=tab.props['name']
        for index in range(5):
            user.find('Simuler neste uttaksl\u00f8p',kind=ui.button).click()
            await user.should_see(load_trials()[index]['name'])
            await asyncio.sleep(.1)
            before=state()
            assert len(before['races'])==index+1
            incident=before['pending_incident']
            with user:
                assert not next(iter(user.find(marker='next-event').elements)).enabled
            title = incident['event']['title'].replace('{runner}', incident['target_name'])
            await user.should_see(title)
            if event_filter == 'pair':
                assert len(set(incident['runner_ids'])) == 2
                description = incident['event']['text']
                for number, name in enumerate(incident['runner_names'], 1):
                    description = description.replace('{runner' + str(number) + '}', name)
                await user.should_see(description)
            if index==0:
                await user.open('/')
                await user.should_see(title)
                assert state()['pending_incident']==incident
            with user:
                dialog=next(e for e in user.client.elements.values() if isinstance(e,ui.dialog) and e.value)
                assert dialog.props.get('persistent')
            choice=incident['event']['choices'][0]
            user.find(kind=ui.button, marker=f"incident-{incident['after_trial']}-{choice['id']}").click()
            await asyncio.sleep(.1)
            from presentation.incidents import incident_text
            await user.should_see(incident_text(choice['result'], incident))
            with user:
                result_dialog = next(e for e in user.find(marker='incident-result').elements if e.value)
                assert any(isinstance(e, ui.label) and e.text == title for e in result_dialog.descendants())
                buttons = [e for e in result_dialog.descendants() if isinstance(e, ui.button)]
                assert len(buttons) == 1
                assert buttons[0].text == 'Lukk'
            user.find(marker='incident-result-close').click()
            assert not result_dialog.value
            after=state()
            assert after['pending_incident'] is None
            assert len(after['incident_history'])==index+1
            assert after['incident_history'][-1]['choice_id']==choice['id']
            assert before['races']==after['races']
            for old,new in zip(before['runners'],after['runners']):
                for key,delta in choice['effects'].items():
                    lo, hi = LIMITS[key]
                    expected=round(max(lo,min(hi,old[key]+delta)),2) if old['id'] in incident['runner_ids'] else old[key]
                    assert new[key]==expected
            if index==0:
                with user:
                    tab=next(e for e in user.client.elements.values() if isinstance(e,ui.tab) and e.props['name'].startswith('Uttak'))
                    tab.tabs.value=tab.props['name']
    assert not [record for record in caplog.records if record.levelname=='ERROR']
