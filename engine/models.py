from dataclasses import dataclass

SKILLS = ('running', 'technique', 'stability', 'relay', 'pressure', 'sprint', 'middle', 'long', 'night')
FATIGUE_LIMITS = (-50, 100)

@dataclass
class Runner:
    id: str
    name: str
    category: str = 'herre'
    club: str = 'NTNUI'
    active: bool = True
    running: float = 70
    technique: float = 70
    stability: float = 70
    relay: float = 70
    pressure: float = 70
    sprint: float = 70
    middle: float = 70
    long: float = 70
    night: float = 70
    form: float = 0
    confidence: float = 50
    fatigue: float = 0
    kitchen: str = ''

    def __post_init__(self):
        if not isinstance(self.kitchen, str):
            raise ValueError('O-kjøkken må være tekst.')
        self.kitchen = self.kitchen.strip()
        if not self.id.strip() or not self.name.strip() or not self.category.strip():
            raise ValueError('ID, navn og klasse er påkrevd.')
        for key in (*SKILLS, 'confidence', 'fatigue'):
            value = getattr(self, key)
            minimum, maximum = FATIGUE_LIMITS if key == 'fatigue' else (0, 100)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not minimum <= value <= maximum:
                raise ValueError(f'{key} må være mellom {minimum} og {maximum}.')
        if not isinstance(self.active, bool):
            raise ValueError('active må være true eller false.')
        if not isinstance(self.form, (int, float)) or not -15 <= self.form <= 15:
            raise ValueError('form må være mellom -15 og 15.')
