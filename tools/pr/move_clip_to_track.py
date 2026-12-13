from model.clip import MoveClipTrackArgs
from service.pr.clip import move_clip_to_track

NAME = "premiere_move_clip_to_track"
DESCRIPTION = "把指定视频或音频片段移到同类型的现有轨道，保留时间、素材裁剪和效果。"
INPUT_MODEL = MoveClipTrackArgs
execute = move_clip_to_track
