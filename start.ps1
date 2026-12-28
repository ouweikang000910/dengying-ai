param([switch]$SetKey,[switch]$Desktop,[switch]$CheckOnly,[switch]$NoBrowser,[int]$Port=8765)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8='1'
$env:PYTHONDONTWRITEBYTECODE='1'
$url="http://127.0.0.1:$Port/"
function Test-LampStudioReady {
 $http=[Net.HttpWebRequest]::Create($url)
 $http.Proxy=$null
 $http.Timeout=1200
 $http.ReadWriteTimeout=1200
 $http.AllowAutoRedirect=$false
 $response=$null
 try{
  $response=$http.GetResponse()
  $reader=New-Object System.IO.StreamReader($response.GetResponseStream())
  try {
   $page=$reader.ReadToEnd()
   return ($response.StatusCode -eq 200 -and $page.Contains('<script src="/studio.js">') -and $page.Contains('<script src="/app.js">'))
  }finally{$reader.Dispose()}
 }catch{return $false}
 finally{if($response){$response.Dispose()}}
}
if($Desktop -and !$CheckOnly -and !$SetKey){
 $listening=[Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
 if(($listening | Where-Object { $_.Port -eq $Port }) -and (Test-LampStudioReady)){
  if(!$NoBrowser){Start-Process -FilePath $url}
  exit 0
 }
 Write-Host '正在启动灯影 AI，请稍候...'
}
$runtime=Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
$local=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$available=@($local,$runtime,(Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'))
$available+=@(Get-Command python.exe -All -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*\WindowsApps\*' } | Select-Object -ExpandProperty Source)
$python=$null
foreach($candidate in $available) {
 if(Test-Path -LiteralPath $candidate){
   & $candidate -c "import sys;sys.exit(0 if (3,12)<=sys.version_info[:2]<=(3,13) and sys.maxsize>2**32 else 1)"
   if($LASTEXITCODE -eq 0){$python=$candidate;break}
 }
}
if(!$python) {
 Write-Host 'Python 3.12 x64 required. Installing for the current user via winget.'
 & winget install --id Python.Python.3.12 --exact --scope user --silent
 $python=Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
 if(!(Test-Path -LiteralPath $python)){throw 'Install Python 3.12 x64 from python.org and run again.'}
}
if($SetKey){
 & $python credentials_win.py --replace
 exit $LASTEXITCODE
}
$probe="import sys;sys.path.insert(0,'.packages');import cv2,numpy,openpyxl,PIL,imageio_ffmpeg;assert cv2.__version__=='4.13.0' and PIL.__version__=='13.0.0' and numpy.__version__=='2.3.5';print('FFmpeg',imageio_ffmpeg.get_ffmpeg_version())"
$probe+=";import onnxruntime"
& $python -c $probe
if($LASTEXITCODE -ne 0){
 if(!(Test-Path -LiteralPath $local)){& $python -m venv .venv}
 $python=$local
 & $python -m pip install --disable-pip-version-check -r requirements.txt
 if($LASTEXITCODE -ne 0){throw 'Dependency install failed. Check the Internet connection and try again.'}
 & $python -c $probe
 if($LASTEXITCODE -ne 0){throw 'Dependency check failed.'}
}
& $python prepare_models.py
if($LASTEXITCODE -ne 0){throw '本地模型准备失败，请查看 README.md 的手动安装方法。'}
Write-Host 'Lamp Studio - ready.'
if($CheckOnly){exit 0}
$serverArgs=@('server.py','--port',"$Port")
if($Desktop){
 $outLog=Join-Path $PSScriptRoot 'desktop.log'
 $errLog=Join-Path $PSScriptRoot 'desktop-error.log'
 $worker=Start-Process -FilePath $python -ArgumentList $serverArgs -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errLog
 $deadline=[DateTime]::UtcNow.AddSeconds(35)
 do{
  Start-Sleep -Milliseconds 300
  if(Test-LampStudioReady){
   Write-Host "灯影 AI 已启动。浏览器地址 $url"
   if(!$NoBrowser){Start-Process -FilePath $url}
   exit 0
  }
 }while(!$worker.HasExited -and [DateTime]::UtcNow -lt $deadline)
 Get-Content -LiteralPath $errLog -Tail 12 -Encoding UTF8
 throw "工作台启动失败，请检查端口 $Port 和日志 $errLog"
}
if(!$NoBrowser){$serverArgs+='--open'}
& $python @serverArgs
exit $LASTEXITCODE
