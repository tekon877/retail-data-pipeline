# Project 1 Setup Log: Local Linux Server Lab

**Author:** Tekon
**Started:** 8 December 2026
**Goal:** Build a local Ubuntu Server VM, reach it securely over SSH, and prepare it to host PostgreSQL for the Project 1 data pipeline.

> Review notes: lines marked **[YOUR WORDS]** are for you to rewrite in your own voice. Delete this note when finished.

---

## 1. Environment

| Item | Value |
|---|---|
| Host OS | Windows 11 Pro (build 26100) |
| Processor | Intel Core i5-7200U, 2 cores / 4 threads |
| RAM | 16 GB |
| Free disk | 292 GB |
| Hypervisor | VirtualBox |
| Guest OS | Ubuntu Server 26.04 LTS |
| VM name | `de-lab-01` |
| Hardware virtualisation | Enabled |

---

## 2. VM Sizing Decision

| Resource | Allocated | Reasoning |
|---|---|---|
| RAM | 4 GB | Headless server running PostgreSQL on about 10,000 rows. Leaves 12 GB for Windows and Power BI. |
| vCPUs | 2 | Half of the 4 available threads, so Windows is not starved. |
| Disk | 25 GB, dynamically allocated | Uses real disk space only as it fills. A fixed disk would reserve all 25 GB upfront for slightly steadier performance. |

I sized the VM this way to give the database just enough resources to run smoothly while leaving the rest for Windows and Power BI, so nothing gets starved and disk space isn't wasted.

---

## 3. Network Design

The VM uses **NAT** networking. It sits at `10.0.2.15`, which cannot be reached from outside by default. To connect, I added a port forwarding rule.

| Field | Value | Meaning |
|---|---|---|
| Name | `ssh` | A label for me. VirtualBox ignores it. |
| Protocol | TCP | The kind of traffic SSH uses. |
| Host IP | `127.0.0.1` | Which address on my Windows PC VirtualBox listens on. Only my own PC can use it. |
| Host Port | `2222` | The door number on Windows that I connect to. I chose it. |
| Guest IP | *(blank)* | VirtualBox forwards to whatever address the VM has. |
| Guest Port | `22` | Where `sshd` listens inside the VM. This must match. |

```
Host IP : Host Port   ->   Guest IP : Guest Port
127.0.0.1 : 2222      ->   (VM) : 22
```

Command used to add the rule (VM powered off):

```powershell
& "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" modifyvm de-lab-01 --natpf1 "ssh,tcp,127.0.0.1,2222,,22"
```

Command used to verify it saved:

```powershell
& "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" showvminfo de-lab-01 --machinereadable | findstr -i "Forwarding"
```

Connecting:

```powershell
ssh -p 2222 tekon@127.0.0.1
```

**Key concepts**

- **Listening:** a program asks the OS to reserve a port and hand it incoming connections. Here, VirtualBox listens on the Windows side (`127.0.0.1:2222`) and `sshd` listens on the VM side (port 22).
- **Narrowest door principle:** `127.0.0.1` restricts the forwarded port to my own PC. An AWS security group applies the same idea by restricting a source IP.
- **Host IP vs firewall source IP:** the Host IP says which of my own addresses to listen on. A firewall source says who is allowed in. They are different things.
- **If my public IP changes:** I update the firewall rule to match my new IP. I do not change my computer to match the rule.

Think of the VM as a separate computer locked inside your PC. The port forwarding rule is like a mail slot: your PC "listens" at 127.0.0.1:2222, and anything arriving there gets passed through to port 22 inside the VM, where sshd is waiting.

Setting it to 127.0.0.1 means the slot only opens to you, not the whole network. It's the same "narrowest door" idea as a firewall allowing just your IP.

And if your public IP changes, you update the firewall rule, not your computer.

---

## 4. Troubleshooting Log

### 4.1 `Connection refused`

- **What it meant:** nothing was listening on port 2222 on Windows.
- **How I proved it:** `netstat -ano | findstr 2222` printed nothing, and `VBoxManage showvminfo` showed no `Forwarding` line. The rule had never been saved.
- **Likely cause:** the VirtualBox GUI showed "none of the guest values should be empty" when I added the rule. I did not confirm this was the reason, but it is the most likely one.
- **Fix:** added the rule with `VBoxManage modifyvm ... --natpf1` while the VM was powered off, then confirmed it with `showvminfo` and `netstat`.

This error taught me to first confirm the rule actually exists (via netstat/showvminfo) before chasing bigger causes. A "connection refused" usually means the door was never opened on the near side.

### 4.2 `Connection reset`

- **What it meant:** Windows accepted the connection, so the host side worked, but nothing answered inside the VM.
- **How I checked:** inside the VM, `sudo systemctl status ssh` and `sudo ss -tlnp | grep :22` to confirm `sshd` was running and listening.
- **Result:** `sshd` was active and listening on port 22 after a restart.

"Refused" means nothing was listening on the near side, so I check the forwarding rule on Windows. "Reset" means the connection got through but nothing answered inside, so I check sshd in the VM. Each points to a different side of the wall.

### 4.3 `REMOTE HOST IDENTIFICATION HAS CHANGED`

- **What it meant:** my `known_hosts` file held old fingerprints for `[127.0.0.1]:2222` that did not match what the VM presented.
- **How I verified it was safe:** I compared the fingerprint in the warning with the one from the VM itself:

```bash
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

Both showed `SHA256:Zu/zvAPNwIajK8AItFo0um2dpvHb4HT/OYcw2D/QHxE`, so the server was my own VM.
- **Fix:** removed the old entries, which were backed up to `known_hosts.old`:

```powershell
ssh-keygen -R "[127.0.0.1]:2222"
```

This warning exists to protect me from connecting to an impostor. SSH remembers each server's fingerprint in known_hosts and warns me when it changes, because that could mean someone is impersonating my server. It's safe to clear only after I've independently confirmed the new fingerprint matches the real server. Here, I checked it against the VM's own key with ssh-keygen -lf, which proved it was my own VM and the old entry was just stale.

### 4.4 A wrong theory worth recording

I saw an address of `192.168.0.7` and suspected the adapter was in Bridged mode. `VBoxManage showvminfo` reported `nic1="nat"`, and the VM's live address was `10.0.2.15`, so the theory was wrong. I tested it instead of assuming it.

---

## 5. Debugging Method

Break the path into links and test one at a time:

```
Windows:2222 -> VirtualBox rule -> VM:22 -> sshd
```

| Link | Command that shows its state |
|---|---|
| Saved VirtualBox rule | `VBoxManage showvminfo ... \| findstr -i "Forwarding"` |
| Windows listener | `netstat -ano \| findstr 2222` |
| VM listener | `sudo ss -tlnp \| grep :22` |
| SSH service | `sudo systemctl status ssh` |

Fix the first broken link rather than guessing.

---

## 6. Result

`ssh -p 2222 tekon@127.0.0.1` from PowerShell opens a session inside the VM. `hostname` and `whoami` both returned `tekon`.

---

## 7. PostgreSQL Setup

### 7.1 System update and install

- Ran `sudo apt update && sudo apt upgrade -y`. Everything updated successfully.
- Checked whether a reboot was needed. It was not:

```bash
[ -f /var/run/reboot-required ] && echo "REBOOT NEEDED" || echo "no reboot needed"
```

- Installed PostgreSQL 18.7:

```bash
sudo apt install -y postgresql postgresql-contrib
```

- Verified the install:

```bash
sudo systemctl status postgresql --no-pager
psql --version
sudo ss -tlnp | grep 5432
```

The service was active, and PostgreSQL was listening on port 5432.

### 7.2 Why PostgreSQL listens on 127.0.0.1

There are two different `127.0.0.1` addresses in this lab, and each means "this machine itself":

| Where | Meaning | Purpose |
|---|---|---|
| VirtualBox port forwarding rule | My Windows PC | Only my PC can use the forwarded SSH port. |
| PostgreSQL `listen_addresses` | The VM | Only programs inside the VM can reach the database. |

They are separate settings and do not affect each other. The database listening only on the VM's loopback is the narrowest door principle again, because a database holds the valuable data.

To let Windows tools such as Power BI reach it later, I would need two deliberate changes: PostgreSQL's `listen_addresses` and a matching `pg_hba.conf` entry, plus a VirtualBox forwarding rule for port 5432. The alternative is an SSH tunnel, which reuses the SSH door I already have.

### 7.3 Database and limited user

Opened the admin shell and created a dedicated role and database:

```bash
sudo -u postgres psql
```

```sql
CREATE ROLE retail_admin WITH LOGIN PASSWORD '<strong-password-not-recorded-here>';
CREATE DATABASE retail_db OWNER retail_admin;
\l
\q
```

`\l` listed `retail_db` among the databases.

**Why I did not use the `postgres` superuser for the pipeline:** using the superuser means any bug or leaked credential gets full power over the whole database. A dedicated `retail_admin` limits the pipeline to one database and keeps the superuser out of daily use, so access is easier to audit and revoke later.

**Note:** `retail_admin` owns `retail_db`, so it has full control inside that one database. It is limited to that database, not to the minimum it needs. Later I will add a read-only role for dashboards, so Power BI can never change or delete data.

### 7.4 Login test over the network path

`sudo -u postgres psql` skips the password because the OS vouches for me. Python and Power BI will connect with a password, so I tested that path:

```bash
psql -h 127.0.0.1 -U retail_admin -d retail_db
```

`\conninfo` confirmed:

| Parameter | Value |
|---|---|
| Database | `retail_db` |
| Client User | `retail_admin` |
| Host / Port | `127.0.0.1` / `5432` |
| Password Used | true |
| Superuser | off |
| SSL | true (TLSv1.3) |

The role is not a superuser, and the connection used a password over TLS.

---

## 8. Next Steps

- [x] Run `sudo apt update && sudo apt upgrade -y`
- [x] Install PostgreSQL
- [x] Create the retail database and a non-admin user
- [ ] Create the GitHub repository and commit this log

---

## 9. What I Would Do Differently

**[YOUR WORDS]** Two or three sentences. For example: what I would check first next time.
