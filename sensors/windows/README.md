# Windows agent

`securewatch-agent.ps1` reads the Windows Security log and sends what matters to SecureWatch, every 2 seconds. It needs only Windows PowerShell 5.1, which every Windows 10, 11 and Server has.

| Windows event | SecureWatch event | Can raise |
|---|---|---|
| 4625 failed logon | `login_failed` | Brute force, credential stuffing, distributed brute force |
| 4624 logon (interactive, network, unlock, remote desktop, cached) | `login_success` | Login after repeated failures |
| 4740 account locked out | `rate_limit_exceeded` | |
| 4720 / 4726 account created / deleted | `privilege_change` | Privilege change after a new login address |
| 4728 / 4732 / 4756 member added to a group | `privilege_change` | same |
| 1102 Security log cleared | `suspicious_file_access` | |

Logons of the computer account, services and system sessions are skipped. The source address is the remote address Windows records; local logons show as `127.0.0.1`.

## A Windows VM in VMware Workstation

1. **Let the VM reach SecureWatch.** In `.env` on the host, set `SENSOR_BIND` to the host's address on the VM network, then run `docker compose up -d`. Find the address with `ipconfig` on the host: *VMware Network Adapter VMnet8* for NAT, *VMnet1* for host-only. SecureWatch then listens on `http://<that address>:8100` for that virtual network only.

   If the VM cannot connect, allow the port in the host firewall (Administrator PowerShell on the host, NAT example):

   ```powershell
   New-NetFirewallRule -DisplayName "SecureWatch sensors from VMs" -Direction Inbound -Protocol TCP `
     -LocalAddress 192.168.114.1 -LocalPort 8100 -RemoteAddress 192.168.114.0/24 -Action Allow
   ```

2. **Create a sensor.** In SecureWatch, open **Sensors**, add one (kind *Log agent*) and copy the key. It is shown once.

3. **Install the agent in the VM.** Copy `securewatch-agent.ps1` into the VM, open PowerShell **as Administrator** in that folder, and run:

   ```powershell
   Test-NetConnection 192.168.114.1 -Port 8100      # should say TcpTestSucceeded : True
   powershell -ExecutionPolicy Bypass -File .\securewatch-agent.ps1 -Install -Url http://192.168.114.1:8100
   ```

   Paste the key when asked; it is not shown. The agent turns on the needed audit settings, stores the key where only administrators and SYSTEM can read it (`C:\ProgramData\SecureWatch`), and starts now and at every boot as a scheduled task.

4. **Check.** Lock the VM's screen and sign in again: a logon appears on **Live**. Type a wrong password at the sign-in screen: a failed logon appears.

To see what it would send without sending anything: `.\securewatch-agent.ps1 -Url http://192.168.114.1:8100 -DryRun`. To remove it: `.\securewatch-agent.ps1 -Uninstall`.

## Seeing detection work

From the **host**, try to connect to the VM with wrong passwords. Windows records each attempt with the host's address, and after five SecureWatch raises *Brute force*:

```powershell
1..6 | ForEach-Object { net use \\<VM-IP>\IPC$ /user:administrator wrong-password-$_ 2>$null; net use \\<VM-IP>\IPC$ /delete 2>$null }
```

This needs file sharing allowed in the VM's firewall (*File and Printer Sharing*), or use Remote Desktop with a wrong password. Windows may lock the account after several failures; that shows up as a lockout event. Only do this against machines you own.

## Security notes

- Within the VM network the agent talks plain HTTP, which suits a lab. On a real network, send to the HTTPS address of a production SecureWatch (`-Url https://watch.example.com`).
- The key only allows sending events. Revoke it on the **Sensors** page if the VM is compromised.
