#!/usr/bin/env python3
"""
Fetch historical variable electricity pricing data from EnergyZero API
"""

# /// script
# requires-python = ">=3.9"
# dependencies = [
#   "requests",
#   "pandas",
#   "python-dateutil",
# ]
# ///

import requests
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional


class EnergyZeroFetcher:
    """
    Fetches historical electricity pricing data from EnergyZero API
    """
    
    def __init__(self, data_dir: str = "./data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(exist_ok=True)
        
    def fetch_energyzero_data(self, start_date: str, end_date: str, 
                             include_vat: bool = True) -> Optional[pd.DataFrame]:
        """
        Fetch day-ahead electricity prices from EnergyZero API
        
        Args:
            start_date: Start date YYYY-MM-DD
            end_date: End date YYYY-MM-DD  
            include_vat: Include VAT/BTW in prices (default: True)
        """
        print(f"Fetching EnergyZero data from {start_date} to {end_date}...")
        
        base_url = "https://api.energyzero.nl/v1/energyprices"
        
        try:
            # Convert dates to required format
            start_dt = pd.Timestamp(start_date).strftime('%Y-%m-%dT%H:%M:%S.000Z')
            end_dt = pd.Timestamp(end_date + ' 23:59:59').strftime('%Y-%m-%dT%H:%M:%S.999Z')
            
            params = {
                'fromDate': start_dt,
                'tillDate': end_dt,
                'interval': 4,  # Hourly data
                'usageType': 1,  # Electricity
                'inclBtw': str(include_vat).lower()
            }
            
            print(f"API call: {base_url}")
            print(f"Parameters: {params}")
            
            response = requests.get(base_url, params=params)
            response.raise_for_status()
            data = response.json()
            
            if 'Prices' not in data or not data['Prices']:
                print("No pricing data returned from EnergyZero API")
                return None
                
            # Parse the pricing data
            records = []
            for price_entry in data['Prices']:
                records.append({
                    'datetime': pd.to_datetime(price_entry['readingDate']),
                    'price_per_kwh': float(price_entry['price'])
                })
                
            df = pd.DataFrame(records)
            df = df.sort_values('datetime')
            
            print(f"Fetched {len(df)} hourly price records")
            print(f"Price range: {df['price_per_kwh'].min():.4f} - {df['price_per_kwh'].max():.4f} EUR/kWh")
            print(f"Average price: {df['price_per_kwh'].mean():.4f} EUR/kWh")
            
            # Save to file
            output_file = self.data_dir / 'energyzero_pricing.csv'
            df.to_csv(output_file, index=False)
            print(f"EnergyZero pricing data saved to {output_file}")
            
            return df
            
        except requests.exceptions.RequestException as e:
            print(f"Error fetching EnergyZero data: {e}")
            return None


def main():
    print("EnergyZero Variable Pricing Data Fetcher")
    print("=" * 60)

    fetcher = EnergyZeroFetcher()
    
    # EnergyZero API (Netherlands)
    print("\nEnergyZero API - Netherlands Day-Ahead Prices")

    start_date = input("Start date (YYYY-MM-DD): ").strip()
    end_date = input("End date (YYYY-MM-DD): ").strip()

    include_vat = (
        input("Include VAT/BTW in prices? (y/n, default: y): ").strip().lower()
    )
    include_vat = include_vat != "n"

    df = fetcher.fetch_energyzero_data(start_date, end_date, include_vat)

    if df is not None:
        print(f"\nFetched {len(df)} hours of EnergyZero pricing data")
        print(f"Average price: {df['price_per_kwh'].mean():.4f} EUR/kWh")
        print(f"Min price: {df['price_per_kwh'].min():.4f} EUR/kWh")
        print(f"Max price: {df['price_per_kwh'].max():.4f} EUR/kWh")
        print(f"Standard deviation: {df['price_per_kwh'].std():.4f} EUR/kWh")
        print("\nDone! You can now use the pricing data with energy_pricing_analyzer.py")
    else:
        print("\nFailed to fetch pricing data. Please check your inputs and try again.")


if __name__ == "__main__":
    main()