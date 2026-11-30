ARG BUILD_FROM
FROM $BUILD_FROM

ENV LANG=C.UTF-8

COPY rootfs/app/requirements.txt /tmp/requirements.txt
RUN pip3 install --no-cache-dir --break-system-packages -r /tmp/requirements.txt \
    || pip3 install --no-cache-dir -r /tmp/requirements.txt

# 撮影日の焼き込み用フォント (DejaVu Sans) と、撮影場所・天気予報の
# 日本語表示用フォント (Noto Sans CJK)。ベースイメージのOSに合わせて
# どちらか一方を使う (失敗しても変換自体は代替フォントで続行できる)
RUN apk add --no-cache font-dejavu font-noto-cjk 2>/dev/null \
    || (apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core fonts-noto-cjk \
        && rm -rf /var/lib/apt/lists/*) \
    || true

COPY rootfs /
RUN chmod a+x /run.sh

CMD [ "/run.sh" ]
