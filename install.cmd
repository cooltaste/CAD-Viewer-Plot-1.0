@echo off
rem 一键安装：双击或在本目录执行 install.cmd
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
