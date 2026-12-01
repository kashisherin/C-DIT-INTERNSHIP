import os
import tempfile
import soundfile as sf
import librosa
import numpy as np

import nemo.collections.asr as nemo_asr


MODEL_NAME = (
    "ai4bharat/"
    "indicconformer_stt_ml_hybrid_ctc_rnnt_large"
)

_model = None


def get_stt_model():
    """
    Load IndicConformer once and reuse the model.
    """

    global _model

    if _model is None:
        _model = nemo_asr.models.ASRModel.from_pretrained(
            model_name=MODEL_NAME
        )

    return _model


def transcribe_audio(audio_path: str) -> str:
    """
    Transcribe an audio file into Malayalam text.

    IndicConformer expects 16 kHz audio.
    """

    if not os.path.exists(audio_path):
        raise FileNotFoundError("Audio file not found.")

    audio, sample_rate = sf.read(audio_path)

    # Convert stereo to mono.
    if audio.ndim > 1:
        audio = np.mean(audio, axis=1)

    # Resample to 16 kHz where necessary.
    if sample_rate != 16000:
        audio = librosa.resample(
            audio.astype(np.float32),
            orig_sr=sample_rate,
            target_sr=16000
        )

    # Create a temporary WAV file.
    with tempfile.NamedTemporaryFile(
        suffix=".wav",
        delete=False
    ) as temp_file:

        temp_path = temp_file.name

    try:
        sf.write(
            temp_path,
            audio,
            16000
        )

        model = get_stt_model()

        result = model.transcribe([temp_path])

        if not result:
            raise RuntimeError("STT returned no transcription.")

        transcription = result[0]

        # Some NeMo versions return a Hypothesis object.
        if hasattr(transcription, "text"):
            transcription = transcription.text

        return str(transcription).strip()

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)