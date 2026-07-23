@echo off
setlocal

set "ROOT=%~dp0"
cd /d "%ROOT%"

if not exist "api\.env" (
  echo [ERROR] 未找到 api\.env
  echo 请先复制 api\.env.example 为 api\.env，并填写 KIMI_API_KEY / SILICONFLOW_API_KEY
  exit /b 1
)

echo [1/4] 检查 Python 依赖
python -c "import fastapi, uvicorn, httpx, dotenv" >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python 依赖未安装，请先执行: pip install -r api/requirements.txt
  exit /b 1
)

echo [2/4] 检查前端依赖
if not exist "node_modules" (
  echo [INFO] 检测到缺少 node_modules，开始执行 npm install
  call npm install
  if errorlevel 1 (
    echo [ERROR] npm install 失败
    exit /b 1
  )
)

echo [3/4] 启动后端 http://127.0.0.1:8000
start "demo2-backend" cmd /k "cd /d %ROOT% && uvicorn api.main:app --reload --host 127.0.0.1 --port 8000"

echo [4/4] 启动前端 http://127.0.0.1:5173
start "demo2-frontend" cmd /k "cd /d %ROOT% && npm run dev -- --host 127.0.0.1"

echo.
echo Demo 服务已启动：
echo - 前端: http://127.0.0.1:5173
echo - 后端: http://127.0.0.1:8000
echo.
echo 如需跑离线评测，请执行：
echo python api\scripts\evaluate_retrieval.py

endlocal
