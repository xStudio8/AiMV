# 音乐MV工作流

## 概述
音乐 MV 全自动制作流水线，12 个线性阶段（s01–s12），由 `_runner` 调度。

## 阶段顺序
MV 12 个阶段制作流程，每个阶段包只服务本阶段的实现与 step。
s01_preprod → s02_model → s03_rig → s04_anim → s05_set → s06_pcg
→ s07_fx → s08_light → s09_camera → s10_color → s11_render → s12_post

前期
全自动化（选题/出歌/音频解析），产出: 歌曲_suno_style.json

角色模型匹配
子步骤	单一功能	        输入	             输出	                              验收标准
S02-1	匹配基础角色​	    风格定义、角色设定	   基础角色资产（如 MetaHuman 基础模型）  基础模型符合歌曲风格
S02-2	捏脸（面部定制）​	基础角色、面部特征需求	调整后的角色头部（参数/预设）	       面部特征符合设定，无穿模
S02-3	换装（服装适配）​	调整后角色、服装资产库	穿戴好服装的最终角色	              服装适配体型，权重正确，无穿模
S02-4	角色资产导出​	    最终角色	           锁定状态的角色资产包	                资产可被 s03_rig 直接读取

Rig

动画
数据驱动口型与肢体
角色绑定 → 口型 → 表情 → 肢体

场景+舞台
匹配与布置场景/舞台资产

程序化
程序化生成与布置辅助元素

特效
添加视觉特效

灯光
场景打光与光影调整

相机分镜
依据 JSON 重拍帧进行机位调度与锁定

色彩
依据 JSON 情绪曲线进行色彩分级

渲染
UE 管线 PostProcess（已实现）：pp_config.py 合并 s01 情绪 + s10 调色 →
pp_settings.json；pp_track.py 把参数写进 MV_Master 相机 PostProcess 属性轨
（UE5.8 无 PP 轨的替代方案）

后期



## 核心约束
- 每个阶段只做一件事，只消费上游数据，只产出下游约定的产物
- 全链路由 `suno_style.json` 驱动，除 s01 外不直接读音频
- 资产只匹配不建模
- 人工闸门：s01 听审、s02 换装确认、s09 锁镜头

## 目录约定
- `_` 前缀：支撑目录（_runner, _shared, _ue_tools），不进入主流程

## 启动
```bash
python -m MV.workflow
python -m MV.workflow --resume-from s04_anim
```
