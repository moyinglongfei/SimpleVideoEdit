from model.layer import EditPathArgs
from service.ae.layer import edit_path

NAME = "edit_path"
DESCRIPTION = (
    "写入 AE 蒙版或形状贝塞尔路径（path 设静态，keyframes 按秒设动画）。"
    "顶点用属性局部坐标、切线相对顶点，变形须保持顶点数量与顺序一致。"
)
INPUT_MODEL = EditPathArgs
execute = edit_path
