from model.ae_composition import CreateCompositionArgs
from service.ae.composition import create_composition

NAME = "ae_create_composition"
DESCRIPTION = "为当前已保存的 AE 工程创建并打开合成，设置宽高、像素比例、时长、帧率和丢帧时间码，然后保存工程。"
INPUT_MODEL = CreateCompositionArgs
execute = create_composition
