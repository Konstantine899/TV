#requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'

# Built-in Guest SID on this machine (local domain prefix + RID 501).
$guestSid = 'S-1-5-21-1634143985-591199653-1563248876-501'
$guest = Get-LocalUser -SID $guestSid
if (-not $guest.Enabled) { Enable-LocalUser -InputObject $guest }
Write-Host "GUEST=$((Get-LocalUser -SID $guestSid).Name) ENABLED=$((Get-LocalUser -SID $guestSid).Enabled)"

# Remove the duplicate firewall rule left by repeated runs.
$rules = @(Get-NetFirewallRule -DisplayName 'tv-fleet SMB 445 (TV segment)')
Write-Host "RULES_BEFORE=$($rules.Count)"
if ($rules.Count -gt 1) { $rules | Select-Object -Skip 1 | Remove-NetFirewallRule }
Write-Host "RULES_AFTER=$((@(Get-NetFirewallRule -DisplayName 'tv-fleet SMB 445 (TV segment)')).Count)"
