# Poultry Operations System

A Python and SQLite command-line system that tracks eggs, sales, buyer debts, expenses, and flock health for each farm in one place.

## What It Does

- Tracks daily egg collections (Old Cage and New Cage good and broken eggs) in trays and loose eggs
- Logs cash, M-Pesa, and credit egg sales, buyer balances, and customer overpayment tags
- Calculates feed costs from bag count and price per bag, and tracks unpaid labor or supplier bills
- Compares daily production across Normal, Sick, and Recovering flock health phases
- Generates daily, weekly, and monthly Profit & Loss reports and multi-tab Excel workbooks

## Setup

Requires Python 3.10 or higher (uses Python standard library only).

## Usage

```bash
python poultry_manager.py
```

## Sample Output

```text
====================================================================
  MULTI-FARM POULTRY MANAGEMENT SYSTEM  |  SELECT ACTIVE FARM
====================================================================
  1. Demo Farm A
  2. Demo Farm B
  3. + Add New Farm
  0. Exit
--------------------------------------------------------------------
Select farm (0-3): 1
```

## Stack

Python, SQLite, JSON
