from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class ProductIn(BaseModel):
    name: str
    short_name: str = ""
    cart_index: int = 1
    original_price: str = ""
    sale_price: str = ""
    voucher_note: str = ""
    badge: str = ""
    usp: str = ""
    specs: str = ""
    description: str = ""
    shipping_policy: str = ""
    return_policy: str = ""
    target_audience: str = ""
    tone: str = ""
    is_pinned: int = 0


class ScriptBlockIn(BaseModel):
    product_id: int
    category: str = "Giới thiệu"
    title: str = ""
    content: str
    audio_file: str = ""
    sort_order: int = 0
    enabled: int = 1
    angle: str = "tổng quan"


class GenerateScriptsRequest(BaseModel):
    product_id: int
    count: int = Field(default=16, ge=4, le=60)
    angle: str = "tổng quan"
    replace_existing: bool = False
    use_offline_template: bool = False


class FaqIn(BaseModel):
    title: str
    keywords: str = ""
    samples: str = ""
    spoken_reply: str
    text_reply: str = ""
    priority: int = 1
    cache_audio: int = 1
    enabled: int = 1


class PronunciationIn(BaseModel):
    pattern: str
    replacement: str
    is_regex: int = 0
    note: str = ""
    enabled: int = 1


class BannedWordIn(BaseModel):
    pattern: str
    action: Literal["replace", "block"] = "replace"
    replacement: str = ""
    reason: str = ""
    enabled: int = 1


class TestPipelineRequest(BaseModel):
    nickname: str = "Mia Store Store 💗"
    comment: str = "Giá sao e"


class TestTextGuardRequest(BaseModel):
    text: str


class SpeakNowRequest(BaseModel):
    text: str
    priority: int = 0
    interrupt: bool = False
    label: str = "Nói thủ công"


class SimulateCommentRequest(BaseModel):
    nickname: str
    comment: str
    event_type: Literal["comment", "join", "gift"] = "comment"
    gift_name: str = ""
    gift_count: int = 1


class ManualReplyRequest(BaseModel):
    nickname: str
    comment: str
    reply_text: str
    interrupt: bool = False


class TtsTestRequest(BaseModel):
    text: str
    engine: Optional[str] = None
    voice: Optional[str] = None
    ref_audio: Optional[str] = None


class ObsConnectRequest(BaseModel):
    host: str = "127.0.0.1"
    port: int = 4455
    password: str = ""


class ObsSceneSwitchRequest(BaseModel):
    scene_name: str


class ObsSourceToggleRequest(BaseModel):
    scene_name: str
    item_id: int
    visible: bool


class ObsToggleRequest(BaseModel):
    enabled: bool


class ObsSetupSceneRequest(BaseModel):
    scene_name: str = "AILive Studio 9:16"
    source_name: str = "AILive Stage"
    stage_url: Optional[str] = None
    width: int = 720
    height: int = 1280


class LiveTalkingOfferRequest(BaseModel):
    sdp: str
    type: str = "offer"


class LiveTalkingSessionRequest(BaseModel):
    sessionid: int


class ChunkDoneRequest(BaseModel):
    item_id: str


class ConvertMediaRequest(BaseModel):
    filename: str
    width: int = 720
    height: int = 1280
    fps: int = 25


class ExtractVoiceRequest(BaseModel):
    filename: str
    start_sec: float = 5.0
    duration_sec: float = 6.0


class TiktokConnectRequest(BaseModel):
    username: str
    mode: Literal["simulator", "tiktok_live"] = "simulator"
    eulerstream_api_key: str = ""


class SettingsPatch(BaseModel):
    values: dict[str, Any]


class OverlayPatch(BaseModel):
    values: dict[str, Any]


class CountdownAction(BaseModel):
    action: Literal["start", "pause", "reset", "set"]
    seconds: Optional[int] = None


class ImportSnapshotRequest(BaseModel):
    snapshot: dict[str, Any]


class PersonaIn(BaseModel):
    name: str
    host_name: str
    style: str
    is_active: int = 0


class AnnouncementIn(BaseModel):
    title: str
    content: str
    interval_min: int = Field(default=10, ge=1, le=240)
    priority: int = 2
    enabled: int = 1


class KbDocIn(BaseModel):
    title: str
    content: str
    enabled: int = 1


class KbSearchRequest(BaseModel):
    query: str
    top_k: int = Field(default=3, ge=1, le=10)


class BlockedUserIn(BaseModel):
    nickname: str
    reason: str = ""


class ModerateCommentRequest(BaseModel):
    action: Literal["approve", "reject"]


class LiveTalkingActionRequest(BaseModel):
    audiotype: int
    reinit: bool = False


class LiveTalkingRecordRequest(BaseModel):
    start: bool
