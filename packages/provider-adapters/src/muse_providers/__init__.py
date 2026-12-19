"""音乐教练的模型适配。默认不调用付费接口。"""

from muse_providers.local_coach import build_local_coach_model

__all__ = ["build_local_coach_model"]
