from model.layer import EditPathArgs
from service.ae.layer import edit_path

NAME = "edit_path"
DESCRIPTION = (
    "写入 AE 蒙版或贝塞尔形状路径。property_path 从 place_mask 或 read_keyframe_properties 获取。"
    "用 path 设置静态路径，或用 keyframes 提供按合成秒数递增的时间与路径值。"
    "顶点使用属性局部坐标，切线相对各自顶点。做路径变形时保持顶点数量、顺序和方向一致。"
)
INPUT_MODEL = EditPathArgs
execute = edit_path
