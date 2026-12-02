"""Printable HTML diploma, with escaped names from the runner dataset."""
from html import escape
from engine.analysis import time_text


def diploma_html(diploma):
    def text(value):
        return escape(str(value), quote=True)
    rows = ''.join(f"<tr><td>{leg['number']}</td><td>{text(leg['runner'])}</td><td>{leg['km']:g} km / {text(leg['light'])}</td><td>{time_text(leg['seconds'])}</td><td>{leg['stage_rank']}</td><td>{time_text(leg['total'])}</td><td>{leg['rank']}</td></tr>" for leg in diploma['legs'])
    return f"""<!doctype html><html lang="nb"><meta charset="utf-8"><title>Seiersdiplom - {text(diploma['team'])}</title>
<style>body{{font:16px Georgia,serif;color:#153c2c;background:#f3f1e7;margin:30px}}main{{background:white;border:8px double #aa873a;padding:35px;max-width:1100px;margin:auto}}h1{{font-size:48px;text-align:center}}h2,p{{text-align:center}}table{{width:100%;border-collapse:collapse;font:14px Arial,sans-serif}}td,th{{padding:10px 5px;border-bottom:1px solid #ddd;text-align:left}}button{{display:block;margin:20px auto;padding:12px}}@media print{{body{{margin:0;background:white}}main{{padding:15px}}button{{display:none}}@page{{size:A4 landscape;margin:12mm}}}}</style>
<main><h1>Seiersdiplom</h1><h2>{text(diploma['event'])} - {text(diploma['relay'])}</h2>
<p>{text(diploma['arena'])} | {text(diploma['dates'])}</p><h2>{text(diploma['team'])}</h2>
<p>Totaltid: <strong>{time_text(diploma['total'])}</strong> | Seiersmargin: <strong>{time_text(diploma['margin'])}</strong></p>
<table><thead><tr><th>Etappe</th><th>Løper</th><th>Løype</th><th>Etappetid</th><th>Etappeplass</th><th>Totaltid</th><th>Lagets plass</th></tr></thead><tbody>{rows}</tbody></table>
<p>NTNUI Orientering Manager - simulert stafett</p><button onclick="window.print()">Skriv ut / lagre som PDF</button></main></html>""".encode('utf-8')


def ultimate_champion_html(diploma):
    """One printable artifact with the winning lineups from both relays."""
    sections = []
    for rid in ('women', 'men'):
        for winner in diploma['winners'][rid]:
            rows = ''.join(
                f"<tr><td>{leg['number']}</td><td>{escape(str(leg['runner']))}</td>"
                f"<td>{time_text(leg['seconds'])}</td></tr>" for leg in winner['legs'])
            sections.append(f"<section><h2>{escape(winner['relay'])} - {escape(winner['team'])}</h2>"
                            f"<p>Totaltid: {time_text(winner['total'])} | Seiersmargin: {time_text(winner['margin'])}</p>"
                            f"<table><thead><tr><th>Etappe</th><th>Løper</th><th>Tid</th></tr></thead><tbody>{rows}</tbody></table></section>")
    return f'''<!doctype html><html lang="nb"><meta charset="utf-8">
<title>Ultimate Champion</title><style>
body{{font:16px Georgia,serif;background:#eef3ef;color:#2d2926;margin:24px}}
main{{max-width:1000px;margin:auto;background:white;border:8px double #fedb00;padding:32px;border-top:16px solid #00843d}}
h1,h2,p{{text-align:center}}h1{{font-size:48px;color:#00843d}}section{{break-inside:avoid;margin:24px 0}}
table{{width:100%;border-collapse:collapse}}td,th{{padding:6px;border-bottom:1px solid #ddd;text-align:left}}
button{{display:block;margin:24px auto;padding:12px}}@media print{{button{{display:none}}body{{background:white;margin:0}}@page{{size:A4;margin:12mm}}}}
</style><main><h1>Ultimate Champion</h1><h2>{escape(diploma['event'])}</h2>
<p>NTNUI vant både dame- og herrestafetten i samme sesong!</p>
<p>{escape(diploma['arena'])} | {escape(diploma['dates'])}</p>
{''.join(sections)}<p>NTNUI Orientering Manager - simulert stafett</p>
<button onclick="window.print()">Skriv ut / lagre som PDF</button></main></html>'''.encode('utf-8')
