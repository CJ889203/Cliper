镜头切分点识别
TranstNetV2+PySceneDetect 
画面识别
CV2

## 镜头切分流水线
主力分割：PySceneDetect + TransNetV2Detector
软转场兜底：ThresholdDetector + FFmpeg
后处理
- 小于 1 秒碎片镜头全部删除；
- 相邻时间差＜0.3 秒的切点合并；
- 连续静态长镜头（画面熵值极低）标记为低优先级片段；
批量调度：多进程池，单 GPU 限制 1 进程推理

![](C:\Users\CaoJing\OneDrive\文档\puml)