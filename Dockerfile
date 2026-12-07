FROM python:3.12-slim
WORKDIR /app
COPY core.py housing.py identity.py maintenance.py repairs.py server.py ./
COPY static ./static
RUN mkdir /data && chown 10001:10001 /data
USER 10001:10001
ENV PYTHONDONTWRITEBYTECODE=1 RENTEASE_DATABASE=/data/rentease.db
EXPOSE 8000
CMD ["python","server.py","--demo","--bind","0.0.0.0"]
