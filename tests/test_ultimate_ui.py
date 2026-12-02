import asyncio
from pathlib import Path
import pytest
from nicegui import ui
from nicegui.testing import user_simulation
import test_awards


@pytest.mark.asyncio
async def test_ultimate_popup_download_and_reopen(tmp_path, monkeypatch):
    data=test_awards.UltimateChampionTests().combined()
    page=tmp_path/'award_page.py'
    page.write_text("from nicegui import ui\nfrom presentation.competition import render_ultimate_champion\n" +
                    "@ui.page('/')\ndef page():\n    state = {}\n    event = " + repr(data) +
                    "\n    @ui.refreshable\n    def content():\n        render_ultimate_champion(event, state)\n    content()\n    ui.button('Refresh award', on_click=content.refresh)\nui.run()\n",encoding='utf-8')
    async with user_simulation(main_file=page) as user:
        await user.open('/')
        await user.should_see('Ultimate Champion!')
        user.find('Last ned Ultimate Champion-diplom',kind=ui.button).click()
        await asyncio.sleep(.1)
        assert len(user.download.http_responses) == 1
        assert b'Herrekavlen' in user.download.http_responses[0].content
        user.find('Lukk',kind=ui.button).click()
        user.find('Refresh award',kind=ui.button).click()
        with user:
            assert not any(e.value for e in user.client.elements.values() if isinstance(e,ui.dialog))
        user.find('Vis Ultimate Champion-diplom',kind=ui.button).click()
        await user.should_see('Ultimate Champion!')
