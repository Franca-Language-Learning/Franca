@echo off
rem Starts the M0 rehearsal report with administrator rights (story E01-019). Double-click this file.
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -NoExit -File \"%~dp0Get-FrancaReport.ps1\"'"
