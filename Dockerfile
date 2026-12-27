FROM python:3.13-slim
# https://github.com/b-pass/pycommflag (MIT), one exact version, with the versions of everything it uses that were tested with it.
# --no-deps, because tensorflow-cpu stands in for tensorflow, which is much larger.
ARG COMMIT=517efbb
COPY requirements.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
 && pip install --no-cache-dir --no-deps "https://github.com/b-pass/pycommflag/archive/${COMMIT}.tar.gz"
# Its trained model, and the one of inaSpeechSegmenter (MIT) for the sound. It would download them by itself, but then without a check.
ENV KERAS_HOME=/models TF_CPP_MIN_LOG_LEVEL=2 PYTHONUNBUFFERED=1 PYTHONPATH=/app DATA_DIR=/data PYCOMMFLAG_VERSION=${COMMIT}
ADD --checksum=sha256:5ac84ca602baf0542f571b3daf8083b1ab16dbd5e7ff00b5552e68567d67677e https://github.com/b-pass/pycommflag/releases/download/models/pycommflag-f20v2-w60x60.keras /models/pycommflag/
ADD --checksum=sha256:f04b5e3c86fa2e81666d106b0867350fe7858c7bd006c2a74c27b5b45507e7d8 https://github.com/ina-foss/inaSpeechSegmenter/releases/download/models/keras_speech_music_noise_cnn.hdf5 /models/inaSpeechSegmenter/
COPY LICENSE THIRD-PARTY.md /app/
COPY mskip /app/mskip
VOLUME /data
ENTRYPOINT ["python", "-m", "mskip"]
CMD ["--help"]
