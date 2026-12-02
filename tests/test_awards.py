import unittest
from engine.competition_analysis import solo_ntnui_leader, victory_diplomas
from presentation.diploma import diploma_html


def event(margin=31, winner='NTNUI 1', complete=True):
    def stage(number):
        rows=[]
        for team,total,rank in [(winner,100*number,1),('Other' if winner=='NTNUI 1' else 'NTNUI 1',100*number+margin,2)]:
            rows.append({'team':team,'name':'Fiktiv <loper> & venn','total':total,'seconds':100,'rank':rank,'stage_rank':rank})
        return rows
    return {'config':{'facts':{'name':'10MILA 2027','arena':'Test','dates':'1.-2. mai'},'relays':{'women':{'name':'Damkavlen','legs':[{'number':i,'km':6.7,'light':'Natt'} for i in (1,2)]}}},'relays':{'women':{'team_names':['NTNUI 1'],'stages':[stage(1),stage(2)] if complete else [stage(1)]}}}


class AwardTests(unittest.TestCase):
    def test_strict_lead_threshold_and_own_team(self):
        self.assertFalse(solo_ntnui_leader(event(30),'women'))
        self.assertTrue(solo_ntnui_leader(event(31),'women'))
        self.assertFalse(solo_ntnui_leader(event(60,'Opponent'),'women'))
        empty=event(); empty['relays']['women']['stages']=[]
        self.assertFalse(solo_ntnui_leader(empty,'women'))

    def test_diploma_only_after_own_victory(self):
        self.assertEqual(victory_diplomas(event(complete=False),'women'),[])
        self.assertEqual(victory_diplomas(event(winner='Opponent'),'women'),[])
        diploma=victory_diplomas(event(61),'women')[0]
        self.assertEqual(diploma['margin'],61)
        self.assertEqual(len(diploma['legs']),2)
        self.assertEqual(diploma['total'],200)
        self.assertEqual(diploma['legs'][1]['number'],2)

    def test_tied_victory_and_safe_printable_export(self):
        diploma=victory_diplomas(event(0),'women')[0]
        self.assertEqual(diploma['margin'],0)
        html=diploma_html(diploma).decode('utf-8')
        self.assertIn('Fiktiv &lt;loper&gt; &amp; venn',html)
        self.assertNotIn('Fiktiv <loper>',html)
        self.assertIn('window.print()',html)
        self.assertIn('Seiersmargin',html)


class UltimateChampionTests(unittest.TestCase):
    def combined(self, **kwargs):
        from copy import deepcopy
        result=event()
        other=event(**kwargs)
        result['relays']['men']=deepcopy(other['relays']['women'])
        result['config']['relays']['men']=deepcopy(other['config']['relays']['women'])
        result['config']['relays']['men']['name']='Herrekavlen'
        return result

    def test_requires_both_complete_and_winning_same_snapshot(self):
        from engine.competition_analysis import ultimate_champion_diploma
        self.assertIsNone(ultimate_champion_diploma(event()))
        self.assertIsNone(ultimate_champion_diploma(self.combined(complete=False)))
        self.assertIsNone(ultimate_champion_diploma(self.combined(winner='Opponent')))
        result=self.combined()
        result['relays']['women']['stages'].pop()
        self.assertIsNone(ultimate_champion_diploma(result))
        self.assertIsNotNone(ultimate_champion_diploma(self.combined()))
        self.assertIsNotNone(ultimate_champion_diploma(self.combined(margin=0)))

    def test_printable_diploma_includes_both_lineups_and_escapes_names(self):
        from engine.competition_analysis import ultimate_champion_diploma
        from presentation.diploma import ultimate_champion_html
        diploma=ultimate_champion_diploma(self.combined())
        html=ultimate_champion_html(diploma).decode('utf-8')
        self.assertIn('Ultimate Champion',html)
        self.assertIn('Damkavlen',html)
        self.assertIn('Herrekavlen',html)
        self.assertEqual(html.count('Fiktiv &lt;loper&gt; &amp; venn'),4)
        self.assertNotIn('Fiktiv <loper>',html)
        self.assertIn('window.print()',html)
