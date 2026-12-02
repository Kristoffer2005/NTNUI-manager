"""Sortable class placements shared by the trial and team selection views."""
from nicegui import ui


def placement_table(races, rows, *, show_category=True, extra_columns=(), **options):
    columns = [{'name': 'name', 'label': 'Løper', 'field': 'name', 'align': 'left', 'sortable': True}]
    if show_category:
        columns.append({'name': 'category', 'label': 'Klasse', 'field': 'category', 'sortable': True})
    for index, race in enumerate(races, 1):
        field = f'race_{index}'
        columns.append({'name': field, 'label': race['name'], 'field': field, 'sortable': True,
                        'headerStyle': 'white-space: normal; min-width: 5rem;'})
    columns.append({'name': 'average', 'label': 'Gjennomsnitt', 'field': 'average', 'sortable': True,
                    ':format': "value => value == null ? '–' : value.toLocaleString('nb-NO', {maximumFractionDigits: 2})"})
    columns.extend(extra_columns)
    return ui.table(columns=columns, rows=rows, row_key='id',
                    pagination={'rowsPerPage': 20, 'sortBy': 'average' if races else 'name'}, **options).classes('w-full')
