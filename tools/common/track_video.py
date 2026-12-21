from model.pr_element import TrackVideoArgs
from service.element.ana import track_video

NAME = "track_video"
DESCRIPTION = (
    "使用 OpenCV 追踪参考视频的平面元素。先按镜头识别移动元素，传原视频 media_path、锚点 start_frame（或 anchor_frame）及目标像素区域 region={x,y,width,height}。"
    "默认双向追踪至目标出现与消失，bidirectional=false 只向后；end_frame 可限制后向范围。默认返回逐帧中心、宽高、顺时针旋转与 tracked 状态。"
    "棋盘格、点阵、线条等短暂装饰元素也应独立标记追踪。tracked=false 可能表示元素消失、遮挡、变化或追踪失败，需结合参考画面确认。"
    "固定位置的彩色棋盘格请使用 tracking_method=checker_grid，标记完整可见的网格区域，返回每帧可见采样格子数、visible_ratio 和 visible_bounds，便于分析逐格揭示与退场；一般移动目标使用 auto。"
    "生长、擦除、遮罩和形变可传 analyze_visibility=true，输出可分割目标的可见像素面积、轮廓、边界增减及扩张/收缩方向。可用 visibility_region 指定涵盖整个变化过程的固定分析范围。可见区域变化描述画面现象，须结合纹理是否变形判断实际 AE 制作方式。"
    "先根据追踪数据自行分析关键节点、运动节奏和速度曲线；难以判断如何复现时才传 fit_curves=true 请求 ae_animation 中的拟合参考。"
    "追踪数据可能存在小范围测量扰动，须检查前后画面和整体运动趋势。小幅、不规则的抖动或短暂反向变化大概率属于追踪误差，应忽略这些扰动，保持平面动效各连续运动阶段的单向、平滑趋势；仅在参考视频中确认确有反向、回弹或抖动时才保留。"
    "追踪数据和拟合关键帧均仅供分析参考，禁止直接全量照搬为 AE 动画。结合镜头设计、合成尺寸、图层锚点和实际预览自行选择关键节点与缓动。"
)
INPUT_MODEL = TrackVideoArgs
execute = track_video
