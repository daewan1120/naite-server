# muul_server/schemas.py
# 요청·응답 모양 (JSON은 camelCase, Java 클라이언트와 맞춤)
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

DAY_KEY = r"^\d{4}-\d{2}-\d{2}$"
Mood = Field(ge=1, le=5)


class Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


# 기기
class DeviceOut(Camel):
    device_id: str
    token: str


# 행동
class ActionOut(Camel):
    id: int
    text: str
    level: int
    minutes: int
    category: str
    times: list[str]
    place: str
    custom: bool
    favorite: bool
    hidden: bool


class ActionCreate(Camel):
    text: str = Field(min_length=1, max_length=200)


class ActionPatch(Camel):
    favorite: Optional[bool] = None
    hidden: Optional[bool] = None


# 기분 무게
Phase = Literal["alone", "before", "after"]


class MoodCreate(Camel):
    created_at: int
    day_key: str = Field(pattern=DAY_KEY)
    mood: int = Mood
    phase: Phase = "alone"
    step_id: Optional[int] = None


class MoodLink(Camel):
    step_id: int
    phase: Phase


class MoodOut(Camel):
    id: int
    day_key: str
    created_at: int
    mood: int
    step_id: Optional[int]
    phase: str


# 한 걸음
class StepCreate(Camel):
    created_at: int
    day_key: str = Field(pattern=DAY_KEY)
    action_id: Optional[int] = None
    action_text: str = Field(min_length=1, max_length=200)
    category: str
    mood_before: int = Mood


class StepPatch(Camel):
    mood_after: Optional[int] = Field(default=None, ge=1, le=5)
    completed: Optional[bool] = None
    duration_sec: Optional[int] = Field(default=None, ge=0)


class StepOut(Camel):
    id: int
    created_at: int
    day_key: str
    action_id: Optional[int]
    action_text: str
    category: str
    mood_before: int
    mood_after: Optional[int]
    completed: bool
    duration_sec: int


# 글과 감정
class EmotionIn(Camel):
    emotions: list[str] = Field(default_factory=list)
    crisis: bool = False
    first_person_ratio: Optional[float] = None
    absolutist_ratio: Optional[float] = None


class EmotionOut(EmotionIn):
    user_corrected: Optional[str] = None


class NoteCreate(Camel):
    created_at: int
    day_key: str = Field(pattern=DAY_KEY)
    text: str = Field(min_length=1, max_length=5000)
    kind: Literal["same_day", "later"] = "same_day"
    step_id: Optional[int] = None
    emotion: Optional[EmotionIn] = None


class EmotionCorrect(Camel):
    user_corrected: str = Field(min_length=1, max_length=100)


class NoteOut(Camel):
    id: int
    day_key: str
    created_at: int
    text: str
    kind: str
    step_id: Optional[int]
    emotion: Optional[EmotionOut]


# 날 표시
class DayMarkOut(Camel):
    day_key: str
    buried_count: int
    crisis_note_id: Optional[int]
    watered: bool


class BuryIn(Camel):
    crisis: bool = False


class CrisisIn(Camel):
    note_id: int


class DayOut(Camel):
    day_key: str
    moods: list[MoodOut]
    steps: list[StepOut]
    notes: list[NoteOut]
    mark: DayMarkOut


# 보여준 행동
class ShownIn(Camel):
    action_ids: list[int]
    shown_at: int


# 버팀목
class SafetyCreate(Camel):
    section: int = Field(ge=1, le=5)
    text: str = Field(min_length=1, max_length=500)
    contact_uri: Optional[str] = None


class SafetyOut(Camel):
    id: int
    section: int
    text: str
    contact_uri: Optional[str]
    sort_order: int


# LLM 중계
class AnalyzeIn(Camel):
    text: str = Field(min_length=1, max_length=5000)


class AnalyzeOut(EmotionIn):
    source: str = "mock"


# 함께 숲
class ForestMeIn(Camel):
    receive_water: bool = True


class ForestMeOut(Camel):
    sharing: bool
    receive_water: bool


class ForestStepIn(Camel):
    action_id: int
    mood_before: int = Mood
    mood_after: Optional[int] = Field(default=None, ge=1, le=5)


class ForestDayIn(Camel):
    mood: int = Field(ge=0, le=5)
    step_count: int = Field(ge=0, le=50)
    bright: bool = False
    steps: list[ForestStepIn] = Field(default_factory=list, max_length=50)


class RingOut(Camel):
    mood: int
    thickness: float
    bright: bool


class TreeOut(Camel):
    share_id: str
    rings: list[RingOut]


class ForestGroupsOut(Camel):
    heavy_today: list[TreeOut]
    similar: list[TreeOut]
    grew_today: list[TreeOut]


class HelpfulOut(Camel):
    action_id: int
    text: str
    category: str
