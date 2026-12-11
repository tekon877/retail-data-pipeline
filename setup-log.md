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

## 8. Dataset Selection (Project 1, Part B)

### 8.1 Choice

| Item | Value |
|---|---|
| Dataset | Sample Superstore (`sample_superstore.csv`) |
| Source | Kaggle |
| Rows | 9,994 |
| Columns | 19 |

**Why this dataset:** it is close to the roadmap's target of about 10,000 rows, it is retail data, and it has the columns needed for three dashboards: financial (sales, profit), product (category, product) and customer (segment, location). It is fairly clean, so Part B can focus on learning the pipeline. A much messier set, such as the UCI Online Retail data, is better saved for Project 4.

**Column names (19):**

| Group | Columns |
|---|---|
| Order | `Row ID`, `Order ID`, `Order Date`, `Ship Date`, `Ship Mode` |
| Customer and place | `Customer ID`, `Segment`, `Country`, `City`, `State`, `Region` |
| Product | `Product ID`, `Category`, `Sub-Category`, `Product Name` |
| Measures | `Sales`, `Quantity`, `Discount`, `Profit` |

This version has no `Postal Code` or `Customer Name` column.

### 8.2 First inspection

I opened the file and looked through it by eye. At about 10,000 rows I could not pinpoint any obvious problems, which says more about the method than the data: hand inspection does not scale, so the data was profiled with code instead. The profiling below found several problems that were invisible by eye.

### 8.3 Profiling results

The first pass used Python's standard library on the file as downloaded. It still has to be reproduced inside the VM with `pandas` (see section 9).

| Check | Result | What to do |
|---|---|---|
| Encoding and shape | UTF-8, no byte-order mark, 9,994 rows, 19 columns, no malformed rows | Nothing |
| Missing values | None. No blank cells in any column | Nothing |
| Exact duplicate rows | 0 | Nothing |
| Near-duplicate rows | Row IDs `3406` and `3407` are identical in every column except `Row ID` | Decide whether it is a genuine repeated order line or a duplicate to drop |
| **Date formats** | **Mixed.** `Order Date` is slash style such as `4/15/2017` in 5,952 rows and zero-padded dash style such as `11-08-2016` in 4,042 rows. `Ship Date` is mixed the same way. | Parse both styles into one `DATE` type |
| Text whitespace | 16 `Product Name` values have a trailing space | Trim before loading |
| Odd characters | 278 `Product Name` values contain non-breaking spaces (`\xa0`) | Replace with normal spaces |
| **Product keys** | 1,862 distinct `Product ID` values but 1,850 distinct names. 32 IDs map to two different names, and 16 names map to two IDs. Each ID has one category and sub-category. | Decide how the products table is keyed |
| Customers | 793 distinct. Each has exactly one `Segment` | Segment can live on the customer |
| Orders | 5,009 distinct. Each has one customer, one order date, one ship date and one ship mode | Those fields can live on the order |
| Locations | 780 of the 793 customers appear with more than one city/state combination | Location belongs on the order, not the customer |
| Numeric columns | All numeric. `Quantity` is a whole number from 1 to 14. `Discount` runs from 0 to 0.8 with 4,798 zeros. | Nothing |
| Profit | Ranges from -6,599.98 to 8,399.98. 1,871 rows are negative and 65 are zero. | Keep. Loss-making lines are a business signal, not an error |
| Country | One value: United States. 49 distinct states and 531 cities | Nothing |

**How the date format was worked out.** In the slash style the second field is above 12 in every row, so it is month/day/year. The dash style never goes above 12 in either field, so it cannot be told apart by looking. I tested both readings against ship dates. Read month-first, every ship date falls 0 to 7 days after its order date and none falls before it. Read day-first, 1,708 rows ship before they were ordered. So the dash style is `MM-DD-YYYY`, and both styles are month-first. A single order always uses one style across all of its lines.

### 8.4 First idea for the tables

My first idea was that the product columns (product ID, name, category and so on) belong in their own table, separate from the orders. The profiling supports that and adds a draft layout, still to be finalised in the schema step:

| Table | Holds | Key notes |
|---|---|---|
| `customers` | `Customer ID`, `Segment` | One row per customer |
| `orders` | `Order ID`, customer, order date, ship date, ship mode, city, state, region | Location sits here because customers ship to many places |
| `products` | Product, name, category, sub-category | Keyed with a new `product_key` (see section 9.2) |
| `order_items` | `Row ID`, order, product, sales, quantity, discount, profit | One row per order line |

### 8.5 Profiling checklist

- [x] Read the file with the correct encoding
- [x] Count missing values per column
- [x] Count exact duplicate rows
- [x] Check that the date columns parse, and in which format
- [x] Postal codes: not applicable, because this version has no `Postal Code` column
- [x] Check whether each product ID maps to exactly one product name (it does not: 32 conflicts)
- [x] Check that numeric columns (sales, profit) contain only numbers
- [ ] Run `check_superstore.py` in the VM to reproduce the profiling counts with `pandas` (the loader repeats the key checks, but this one is still to do)
- [x] Decide what to do with the near-duplicate rows `3406` and `3407` (kept both, see section 9.2)
- [x] Decide how the products table is keyed (new `product_key`, see section 9.2)

---

## 9. Schema Design and Data Load

### 9.1 Moving the data into the VM

Copied the CSV from Windows into the VM over the same SSH door, with `scp`. Note the capital `-P` for the port, which is the opposite of `ssh -p`:

```powershell
scp -P 2222 "$HOME\Downloads\Sample_ Superstore.csv" tekon@127.0.0.1:~/superstore.csv
```

Checked it arrived intact: 2.1 MB and 9,995 lines (9,994 rows plus the header).

Python 3.14 was already on the server but `pandas` was not. Ubuntu blocks `pip install` into the system Python because the operating system's own tools depend on it, so I used a **virtual environment**, a private folder of packages for one project:

```bash
sudo apt install -y python3-venv python3-pip
mkdir -p ~/retail-pipeline/data
cd ~/retail-pipeline
python3 -m venv .venv
source .venv/bin/activate
pip install pandas sqlalchemy psycopg2-binary
```

| Package | Version | Used for |
|---|---|---|
| `pandas` | 3.1.2 | Reading and cleaning the CSV |
| `sqlalchemy` | 2.1.10 | Connecting to PostgreSQL and writing the tables |
| `psycopg2-binary` | 2.9.13 | The driver SQLAlchemy uses to talk to PostgreSQL |

### 9.2 Design decisions

**Four tables:**

```
customers ──< orders ──< order_items >── products
```

| Table | Key | Notes |
|---|---|---|
| `customers` | `customer_id` | One row per customer, with its segment |
| `orders` | `order_id` | Dates, ship mode and **location** live here, because customers ship to many places. Checked: every order has exactly one city, state and region |
| `products` | `product_key` (new, auto-numbered) | `UNIQUE (product_id, product_name)` |
| `order_items` | `row_id` | One row per order line, pointing to its order and product |

**Product key.** In the source, 32 product IDs each carry two different products (`FUR-FU-10004848` is both a wooden picture frame and a wall clock), and 16 product names carry several IDs (generic names such as "Staples" have up to 10). Trimming the spaces and fixing the odd characters did not change those counts, so these are real conflicts in the source, not formatting noise. Neither the ID nor the name can be a key, so I chose a **surrogate key**: a new auto-numbered `product_key`, with the original `Product ID` kept as an ordinary column so every row can be traced back to the source.

**The risk, and how it is controlled.** A surrogate key does not decide what makes two rows the same product, and an auto-numbered key will happily number the same product twice if it is loaded twice. So the natural identity is enforced separately: `UNIQUE (product_id, product_name)`. There are 1,894 distinct pairs, so `products` has 1,894 rows.

**Near-duplicate rows.** Rows `3406` and `3407` match in every column except `Row ID`. They are two lines of the same order, so I kept both. `Row ID` is the primary key of `order_items`, and the source treats them as separate lines.

**Constraints that guard the data.** The database refuses a ship date earlier than the order date, a quantity of zero or less, a discount outside 0 to 1, and negative sales. Foreign keys refuse an order line whose order or product does not exist. Negative profit is allowed on purpose: 1,871 order lines lose money, and that is a business signal, not an error.

**Indexes.** On `orders(customer_id)`, `orders(order_date)`, `order_items(order_id)` and `order_items(product_key)`, because those are the columns the dashboards will join and filter on.

The full definition is in `schema.sql`, which drops and rebuilds the tables so it is safe to re-run.

### 9.3 The loading script

`load_superstore.py` runs four stages:

1. **Extract.** Read every column as text, so pandas cannot guess types and silently damage values.
2. **Clean.** Replace the non-breaking spaces, collapse repeated spaces and trim the ends. Parse the two date styles, each with its own explicit format. Convert the numbers to exact decimals.
3. **Build tables.** Split the flat file into the four tables, and refuse to continue if any key is not unique.
4. **Load.** Write everything in **one transaction**, then check the counts and totals before committing. If anything fails, nothing is half-loaded.

Design choices worth remembering:

- **Dates.** One column mixed `MM/DD/YYYY` and `MM-DD-YYYY`. The dash style could not be identified by looking at it, because no value went above 12 in either field. I tested both readings against the ship dates: read month-first, every order ships 0 to 7 days after it was placed, and read day-first, 1,708 rows ship before they were ordered.
- **Exact decimals.** Money is held as `Decimal`, not float, so no rounding noise creeps in.
- **Product keys.** The database hands out `product_key` when products are inserted, so the script reads the keys back and attaches them to each order line.
- **Re-runnable.** The load empties the tables first, so running it twice does not duplicate rows.
- **Password.** Read from the `RETAIL_DB_PASSWORD` environment variable, never written in the file, because the file goes on GitHub. Entered with `read -s`, which neither shows it nor saves it in the shell history.
- **Dry run.** `--dry-run` does everything except write to the database, so the cleaning can be tested on its own.

### 9.4 Result

| Table | Rows loaded |
|---|---|
| `customers` | 793 |
| `products` | 1,894 |
| `orders` | 5,009 |
| `order_items` | 9,994 |

Total sales of 2,297,200.8603 and total profit of 286,397.0217 match the CSV exactly.

I also checked the result from the database's side with a join across two tables:

```sql
SELECT p.category, ROUND(SUM(oi.sales),2) AS sales, ROUND(SUM(oi.profit),2) AS profit
FROM order_items oi JOIN products p USING (product_key)
GROUP BY p.category ORDER BY sales DESC;
```

| Category | Sales | Profit |
|---|---|---|
| Technology | 836,154.03 | 145,454.95 |
| Furniture | 741,999.80 | 18,451.27 |
| Office Supplies | 719,047.03 | 122,490.80 |

Furniture earns almost as much in sales as Technology but about a tenth of the profit. That is the kind of finding the Product Performance dashboard should show.

---

## 10. Next Steps

- [x] Run `sudo apt update && sudo apt upgrade -y`
- [x] Install PostgreSQL
- [x] Create the retail database and a non-admin user
- [x] Create the GitHub repository and commit this log
- [x] Copy the dataset into the VM with `scp`
- [x] Design the relational schema
- [x] Write the cleaning and loading script, and load the data
- [ ] Run `check_superstore.py` in the VM (profiling with `pandas`)
- [ ] Add `schema.sql`, `load_superstore.py` and a `.gitignore` to the GitHub repository
- [ ] Draw the ERD
- [ ] Create a read-only database role for the dashboards
- [ ] Connect Power BI to the database
- [ ] Build the three dashboards: Financial Health, Product Performance, Customer Demographics
- [ ] Record the 1-minute Loom walkthrough
- [ ] Finish the README: architecture diagram, tech stack, how to run it

---

