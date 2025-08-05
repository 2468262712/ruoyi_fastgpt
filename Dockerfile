# 构建阶段
FROM python:3.10-slim as builder
WORKDIR /app
COPY requirements.txt .

# 使用国内镜像源并设置超时/重试
RUN pip install --user --no-cache-dir -r requirements.txt \
    --index-url https://pypi.tuna.tsinghua.edu.cn/simple \
    --trusted-host pypi.tuna.tsinghua.edu.cn \
    --timeout 120 \
    --retries 5

# 运行时阶段
FROM python:3.10-slim
WORKDIR /app

# 从构建阶段复制已安装的Python包
COPY --from=builder /root/.local /root/.local
ENV PATH=/root/.local/bin:$PATH

# 复制当前目录所有文件(除.dockerignore排除的)
COPY . .

EXPOSE 9099
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "9099"]