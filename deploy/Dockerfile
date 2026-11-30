FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY . .
# Chỉ dùng thư viện chuẩn Python (không cần pip install thêm package bên ngoài)
RUN mkdir -p /data /logs /samples
CMD ["python", "visual_demo.py"]
