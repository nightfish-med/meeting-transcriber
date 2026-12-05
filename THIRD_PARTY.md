# 第三方來源

本專案的入口、介面及整理程式採 MIT 授權。模型權重與第三方套件沒有包含在倉庫中，各自適用原作者授權；安裝後請保留套件附帶的授權聲明。

| 來源 | 用途 | 官方來源與授權 |
|---|---|---|
| OpenAI Whisper large-v3-turbo | 第一份辨識稿 | https://huggingface.co/openai/whisper-large-v3-turbo ，MIT |
| MediaTek Breeze ASR 25 | 台灣中文／中英混用辨識 | https://huggingface.co/MediaTek-Research/Breeze-ASR-25 ，Apache-2.0 |
| Qwen3-ASR-1.7B | 另一份多語辨識稿 | https://huggingface.co/Qwen/Qwen3-ASR-1.7B ，Apache-2.0 |
| Qwen3-ASR Python package | Qwen 執行接法 | https://github.com/QwenLM/Qwen3-ASR ，Apache-2.0 |
| Transformers / Accelerate / Hugging Face Hub | 模型載入與官方下載 | https://github.com/huggingface/transformers ，Apache-2.0；其餘以各套件聲明為準 |
| PyTorch | CPU／MPS／CUDA 執行 | https://github.com/pytorch/pytorch/blob/main/LICENSE |
| OpenCC Python reimplementation | 中文字形轉換 | https://github.com/yichen0831/opencc-python ，以該套件授權為準 |
| FFmpeg | 本機音訊格式轉換 | https://ffmpeg.org/legal.html ，依使用者安裝的建置版本而異 |
| Claude Code | 可選的文字融合 | https://code.claude.com/docs/en/cli-reference ，為需自行安裝／登入的外部產品，不隨本專案散布 |

介面的配色、設定格、歷史清單與逐字稿操作參考作者原有的電腦版語音轉文字工具；文字對齊與接段沿用原有的多版融合方法。公開版不含該工具的錄音、逐字稿、聲紋、教學材料或私人設定。
