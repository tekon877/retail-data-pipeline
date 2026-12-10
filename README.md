# Retail Data Pipeline

A local data platform that loads retail sales data into PostgreSQL on an Ubuntu Server VM and feeds executive dashboards. Project 1 of a four-project path through infrastructure and data analytics.

## Status

In progress. Part A (server foundation) is done. Parts B to D are next.

## Architecture

```
Windows PC -> VirtualBox (NAT, port forwarding) -> Ubuntu Server VM -> PostgreSQL
```

## Tech stack

- Ubuntu Server 26.04 LTS in VirtualBox
- PostgreSQL 18
- Python (pandas, SQLAlchemy), planned
- Power BI, planned

## Documentation

- [Setup log](setup-log.md): VM sizing, networking, troubleshooting and PostgreSQL setup
