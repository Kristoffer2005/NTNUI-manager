"""Excel input for the shared starting roster, independent of NiceGUI."""
from base64 import b64decode
from binascii import Error as Base64Error
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile

from .database import examples, validate_roster
from .models import FATIGUE_LIMITS, Runner

COLUMNS = tuple(Runner.__dataclass_fields__)


def read_roster_excel(path):
    """Read the Runners sheet. Blank optional cells use Runner defaults.

    Runner validates the allowed ranges for numeric columns.
    Formula cells are rejected so results do not depend on Excel's cached values.
    """
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException
    try:
        book = load_workbook(path, read_only=True, data_only=False)
    except (OSError, BadZipFile, InvalidFileException, ValueError) as error:
        filename = 'runners.xlsx' if isinstance(path, BytesIO) else Path(path).name
        raise ValueError(f'Kan ikke lese Excel-filen {filename}: {error}') from error
    try:
        if 'Runners' not in book.sheetnames:
            raise ValueError('Excel-filen mangler arket Runners.')
        rows = book['Runners'].iter_rows()
        header = next(rows, ())
        columns = [str(cell.value).strip() if cell.value is not None else '' for cell in header]
        columns = ['kitchen' if name.casefold() in ('o-kjøkken', 'o-køkken') else name for name in columns]
        named = [name for name in columns if name]
        if len(named) != len(set(named)):
            raise ValueError('Excel har dupliserte kolonnenavn.')
        unknown = set(named) - set(COLUMNS)
        if unknown:
            raise ValueError('Ukjente Excel-kolonner: ' + ', '.join(sorted(unknown)))
        if not {'id', 'name'} <= set(named):
            raise ValueError('Excel må ha kolonnene id og name i rad 1.')
        roster = []
        seen = set()
        for row_number, cells in enumerate(rows, 2):
            if all(cell.value is None for cell in cells):
                continue
            try:
                data = {}
                for column, cell in zip(columns, cells):
                    value = cell.value
                    if cell.data_type == 'f':
                        raise ValueError(f'{column or cell.coordinate}: bruk en verdi, ikke en formel.')
                    if not column:
                        if value is not None:
                            raise ValueError(f'{cell.coordinate}: kolonnen mangler navn.')
                        continue
                    if value is None or isinstance(value, str) and not value.strip():
                        continue
                    if column in ('id', 'name', 'category', 'club', 'kitchen'):
                        if column == 'id' and isinstance(value, (int, float)) and not isinstance(value, bool):
                            value = str(int(value)) if value == int(value) else str(value)
                        if not isinstance(value, str):
                            raise ValueError(f'{column} må være tekst.')
                        value = value.strip()
                    elif column == 'active':
                        if isinstance(value, str):
                            normalized = value.strip().lower()
                            if normalized not in ('true', 'false', 'ja', 'nei', '1', '0'):
                                raise ValueError('active må være TRUE/FALSE eller ja/nei.')
                            value = normalized in ('true', 'ja', '1')
                        elif value in (0, 1):
                            value = bool(value)
                    elif isinstance(value, str):
                        value = float(value.strip().replace(',', '.'))
                    data[column] = value
                runner = asdict(Runner(**data))
                if runner['id'] in seen:
                    raise ValueError(f"Duplisert ID: {runner['id']}")
                seen.add(runner['id'])
                roster.append(runner)
            except (ValueError, TypeError, AttributeError) as error:
                raise ValueError(f'Excel rad {row_number}: {error}') from error
        return validate_roster(roster)
    finally:
        book.close()


def starting_roster(directory, private_roster_path=None):
    """Prefer the local workbook, then a Base64-encoded Render secret file."""
    path = Path(directory) / 'runners.xlsx'
    if path.exists():
        return read_roster_excel(path)
    if private_roster_path is None or not private_roster_path.exists():
        return examples()
    try:
        workbook_data = b64decode(private_roster_path.read_bytes().strip(), validate=True)
    except (OSError, Base64Error) as error:
        raise ValueError('Kunne ikke lese den private løperfila på Render.') from error
    with BytesIO(workbook_data) as workbook:
        return read_roster_excel(workbook)


def create_roster_template(path):
    """Create an editable workbook containing only fictional example runners."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.utils import get_column_letter
    book = Workbook()
    sheet = book.active
    sheet.title = 'Runners'
    sheet.append(COLUMNS)
    for runner in examples():
        sheet.append([runner[column] for column in COLUMNS])
    sheet.freeze_panes = 'A2'
    sheet.auto_filter.ref = sheet.dimensions
    bounds = {'form': (-15, 15), 'fatigue': FATIGUE_LIMITS}
    for index, column in enumerate(COLUMNS, 1):
        sheet.cell(1, index).font = Font(bold=True)
        sheet.column_dimensions[get_column_letter(index)].width = 24 if column == 'name' else 16
        if column == 'id':
            for row in range(2, sheet.max_row + 1):
                sheet.cell(row, index).number_format = '@'
        if column not in ('id', 'name', 'category', 'club', 'active', 'kitchen'):
            minimum, maximum = bounds.get(column, (0, 100))
            validation = DataValidation(type='decimal', operator='between', formula1=minimum, formula2=maximum, allow_blank=True)
            validation.showErrorMessage = True
            validation.error = 'Verdien er utenfor tillatt intervall.'
            sheet.add_data_validation(validation)
            validation.add(f'{get_column_letter(index)}2:{get_column_letter(index)}10000')
    guide = book.create_sheet('Veiledning')
    for text in (
        'Felles startdatasett: rediger Runners og lagre som data/runners.xlsx.',
        'En rad per fiktiv løper. Behold kolonnenavnene i rad 1.',
        'id: unik tekst-ID. name: navn. Begge er påkrevd.',
        'category: klasse, standard herre. club: klubb, standard NTNUI.',
        'active: TRUE/FALSE eller ja/nei. Tom celle betyr aktiv.',
        'running, technique, stability, relay, pressure, sprint, middle, long, night: 0-100, standard 70.',
        'confidence: 0-100, standard 50.',
        f'fatigue: {FATIGUE_LIMITS[0]} til {FATIGUE_LIMITS[1]}, standard 0. Negative verdier betyr overskudd.',
        'form: -15 til 15, standard 0. Sesongstart trekker egen form fra seed.',
        'Valgfrie tomme celler bruker standardverdier. Bruk verdier, ikke formler.',
        'Nye spill og nullstilling leser filen på nytt. Lagrede spill beholdes.',
        'Lukk filen i Excel etter lagring. Ingen serveromstart er nødvendig.',
    ):
        guide.append([text])
    guide.column_dimensions['A'].width = 115
    book.save(path)
    book.close()
