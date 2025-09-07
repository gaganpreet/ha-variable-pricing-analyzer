#!/usr/bin/env python3
"""
Fetch historical variable electricity pricing data from various sources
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
import json
from pathlib import Path
from typing import Optional, Dict, List
import time

class VariablePricingFetcher:
    """
    Fetches historical electricity pricing data from various sources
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
    
    def fetch_entsoe_data(self, token: str, bidding_zone: str, 
                         start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        """
        Fetch day-ahead prices from ENTSO-E Transparency Platform
        
        Args:
            token: API token from ENTSO-E (register at transparency.entsoe.eu)
            bidding_zone: EIC code for bidding zone (e.g., '10YNL----------L' for Netherlands)
            start_date: Start date YYYY-MM-DD
            end_date: End date YYYY-MM-DD
            
        Common bidding zones:
            Netherlands: 10YNL----------L
            Belgium: 10YBE----------2
            Germany: 10Y1001A1001A82H
            France: 10YFR-RTE------C
            Spain: 10YES-REE------0
            Italy: 10YIT-GRTN-----B
        """
        print(f"Fetching ENTSO-E data for {bidding_zone} from {start_date} to {end_date}...")
        
        base_url = "https://web-api.tp.entsoe.eu/api"
        
        # Convert dates to required format
        start = pd.Timestamp(start_date).strftime('%Y%m%d%H%M')
        end = pd.Timestamp(end_date).strftime('%Y%m%d%H%M')
        
        params = {
            'securityToken': token,
            'documentType': 'A44',  # Day-ahead prices
            'in_Domain': bidding_zone,
            'out_Domain': bidding_zone,
            'periodStart': start,
            'periodEnd': end
        }
        
        try:
            response = requests.get(base_url, params=params)
            response.raise_for_status()
            
            # Parse XML response (simplified - you may need xml parsing library for production)
            # This is a placeholder for the actual XML parsing
            print("Note: ENTSO-E returns XML data that needs parsing.")
            print("For production use, implement XML parsing or use entsoe-py library")
            
            return None
            
        except requests.exceptions.RequestException as e:
            print(f"Error fetching ENTSO-E data: {e}")
            return None
            
    def fetch_nordpool_data(self, area: str, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        """
        Fetch day-ahead prices from Nord Pool (Nordic and Baltic countries)
        
        Args:
            area: Price area (e.g., 'SE1', 'NO1', 'FI', 'DK1', 'EE')
            start_date: Start date YYYY-MM-DD
            end_date: End date YYYY-MM-DD
        """
        print(f"Fetching Nord Pool data for {area}...")
        
        # Note: Nord Pool requires specific API access
        # This is a template for the structure
        base_url = "https://www.nordpoolgroup.com/api/marketdata/page/10"
        
        print("Note: Nord Pool requires API credentials.")
        print("Visit www.nordpoolgroup.com for API access")
        
        return None
        
    def generate_mock_variable_pricing(self, start_date: str, end_date: str,
                                      base_price: float = 0.15,
                                      region: str = "generic") -> pd.DataFrame:
        """
        Generate realistic mock variable pricing data based on typical patterns
        
        Args:
            start_date: Start date YYYY-MM-DD
            end_date: End date YYYY-MM-DD
            base_price: Base price in EUR/kWh
            region: Region for pattern ('NL', 'BE', 'DE', 'FR', 'generic')
        """
        import numpy as np
        
        print(f"Generating mock variable pricing data for {region}...")
        
        # Regional patterns
        regional_params = {
            'NL': {'volatility': 0.15, 'peak_factor': 1.4, 'night_discount': 0.3},
            'BE': {'volatility': 0.12, 'peak_factor': 1.35, 'night_discount': 0.25},
            'DE': {'volatility': 0.18, 'peak_factor': 1.5, 'night_discount': 0.35},
            'FR': {'volatility': 0.20, 'peak_factor': 1.6, 'night_discount': 0.4},
            'generic': {'volatility': 0.15, 'peak_factor': 1.4, 'night_discount': 0.3}
        }
        
        params = regional_params.get(region, regional_params['generic'])
        
        # Generate hourly timestamps
        date_range = pd.date_range(start=start_date, end=end_date, freq='h')
        
        np.random.seed(42)  # For reproducibility
        
        prices = []
        for timestamp in date_range:
            hour = timestamp.hour
            month = timestamp.month
            weekday = timestamp.weekday()
            
            # Base price with seasonal variation
            seasonal_factor = 1 + 0.2 * np.cos(2 * np.pi * (month - 1) / 12)
            
            # Time-of-day pattern
            if 0 <= hour < 6:  # Night
                tod_factor = 1 - params['night_discount']
            elif 6 <= hour < 9:  # Morning peak
                tod_factor = params['peak_factor'] * 0.9
            elif 9 <= hour < 17:  # Day
                tod_factor = 1.0
            elif 17 <= hour < 21:  # Evening peak
                tod_factor = params['peak_factor']
            else:  # Late evening
                tod_factor = 0.85
                
            # Weekend discount
            weekend_factor = 0.9 if weekday >= 5 else 1.0
            
            # Random market volatility
            volatility = np.random.normal(1.0, params['volatility'])
            
            # Calculate final price
            price = base_price * seasonal_factor * tod_factor * weekend_factor * volatility
            price = max(price, 0.01)  # Ensure positive prices
            
            prices.append(price)
            
        df = pd.DataFrame({
            'datetime': date_range,
            'price_per_kwh': prices
        })
        
        # Save to file
        output_file = self.data_dir / f'variable_pricing_{region}.csv'
        df.to_csv(output_file, index=False)
        print(f"Mock pricing data saved to {output_file}")
        
        return df
        
    def fetch_epex_spot_data(self, country: str, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        """
        Template for fetching EPEX SPOT data (Central European power exchange)
        
        Args:
            country: Country code (DE, FR, CH, AT, etc.)
            start_date: Start date YYYY-MM-DD
            end_date: End date YYYY-MM-DD
        """
        print(f"EPEX SPOT data fetching for {country}...")
        print("Note: EPEX SPOT requires commercial API access")
        print("Visit www.epexspot.com for API information")
        
        return None
        
    def convert_to_analyzer_format(self, df: pd.DataFrame, 
                                  price_column: str = 'price',
                                  output_file: str = None) -> pd.DataFrame:
        """
        Convert pricing data to the format expected by the analyzer
        
        Args:
            df: DataFrame with pricing data
            price_column: Name of the price column
            output_file: Optional output file path
        """
        # Ensure we have the required columns
        result = pd.DataFrame({
            'datetime': pd.to_datetime(df.index if df.index.name else df['datetime']),
            'price_per_kwh': df[price_column]
        })
        
        result = result.sort_values('datetime')
        
        if output_file:
            result.to_csv(output_file, index=False)
            print(f"Formatted data saved to {output_file}")
            
        return result

def main():
    print("Variable Electricity Pricing Data Fetcher")
    print("="*60)
    
    fetcher = VariablePricingFetcher()
    
    print("\nSelect data source:")
    print("1. EnergyZero API (Netherlands)")
    print("2. Generate mock data (for testing)")
    print("3. ENTSO-E (European Network)")
    print("4. Nord Pool (Nordic/Baltic)")
    print("5. EPEX SPOT (Central Europe)")
    print("6. Import from CSV file")
    
    choice = input("\nSelect option (1-6): ").strip()
    
    if choice == '1':
        # EnergyZero API (Netherlands)
        print("\nEnergyZero API - Netherlands Day-Ahead Prices")
        
        start_date = input("Start date (YYYY-MM-DD): ").strip()
        end_date = input("End date (YYYY-MM-DD): ").strip()
        
        include_vat = input("Include VAT/BTW in prices? (y/n, default: y): ").strip().lower()
        include_vat = include_vat != 'n'
        
        df = fetcher.fetch_energyzero_data(start_date, end_date, include_vat)
        
        if df is not None:
            print(f"\nFetched {len(df)} hours of EnergyZero pricing data")
            print(f"Average price: {df['price_per_kwh'].mean():.4f} EUR/kWh")
            print(f"Min price: {df['price_per_kwh'].min():.4f} EUR/kWh") 
            print(f"Max price: {df['price_per_kwh'].max():.4f} EUR/kWh")
            print(f"Standard deviation: {df['price_per_kwh'].std():.4f} EUR/kWh")
            
    elif choice == '2':
        # Generate mock data
        print("\nSelect region for realistic patterns:")
        print("1. Netherlands (NL)")
        print("2. Belgium (BE)")
        print("3. Germany (DE)")
        print("4. France (FR)")
        print("5. Generic European")
        
        region_choice = input("Select region (1-5): ").strip()
        regions = {'1': 'NL', '2': 'BE', '3': 'DE', '4': 'FR', '5': 'generic'}
        region = regions.get(region_choice, 'generic')
        
        start_date = input("Start date (YYYY-MM-DD, default: 2024-01-01): ").strip() or "2024-01-01"
        end_date = input("End date (YYYY-MM-DD, default: 2024-12-31): ").strip() or "2024-12-31"
        base_price = float(input("Base price EUR/kWh (default: 0.15): ").strip() or "0.15")
        
        df = fetcher.generate_mock_variable_pricing(start_date, end_date, base_price, region)
        
        if df is not None:
            print(f"\nGenerated {len(df)} hours of pricing data")
            print(f"Average price: {df['price_per_kwh'].mean():.4f} EUR/kWh")
            print(f"Min price: {df['price_per_kwh'].min():.4f} EUR/kWh")
            print(f"Max price: {df['price_per_kwh'].max():.4f} EUR/kWh")
            print(f"Standard deviation: {df['price_per_kwh'].std():.4f} EUR/kWh")
            
    elif choice == '3':
        print("\nENTSO-E Data Fetching")
        print("You need an API token from transparency.entsoe.eu")
        token = input("Enter ENTSO-E API token: ").strip()
        
        print("\nCommon bidding zones:")
        print("1. Netherlands (10YNL----------L)")
        print("2. Belgium (10YBE----------2)")
        print("3. Germany (10Y1001A1001A82H)")
        print("4. France (10YFR-RTE------C)")
        print("5. Custom")
        
        zone_choice = input("Select zone (1-5): ").strip()
        zones = {
            '1': '10YNL----------L',
            '2': '10YBE----------2',
            '3': '10Y1001A1001A82H',
            '4': '10YFR-RTE------C'
        }
        
        if zone_choice == '5':
            bidding_zone = input("Enter bidding zone EIC code: ").strip()
        else:
            bidding_zone = zones.get(zone_choice, '10YNL----------L')
            
        start_date = input("Start date (YYYY-MM-DD): ").strip()
        end_date = input("End date (YYYY-MM-DD): ").strip()
        
        df = fetcher.fetch_entsoe_data(token, bidding_zone, start_date, end_date)
        
    elif choice == '4':
        print("\nNord Pool Data Fetching")
        area = input("Enter price area (e.g., SE1, NO1, FI, DK1): ").strip()
        start_date = input("Start date (YYYY-MM-DD): ").strip()
        end_date = input("End date (YYYY-MM-DD): ").strip()
        
        df = fetcher.fetch_nordpool_data(area, start_date, end_date)
        
    elif choice == '5':
        print("\nEPEX SPOT Data Fetching")
        country = input("Enter country code (DE, FR, CH, AT): ").strip()
        start_date = input("Start date (YYYY-MM-DD): ").strip()
        end_date = input("End date (YYYY-MM-DD): ").strip()
        
        df = fetcher.fetch_epex_spot_data(country, start_date, end_date)
        
    elif choice == '6':
        print("\nImport from CSV file")
        file_path = input("Enter CSV file path: ").strip()
        
        try:
            df = pd.read_csv(file_path)
            print(f"Loaded {len(df)} rows from {file_path}")
            
            print("\nAvailable columns:", list(df.columns))
            datetime_col = input("Enter datetime column name: ").strip()
            price_col = input("Enter price column name: ").strip()
            
            # Convert to standard format
            df['datetime'] = pd.to_datetime(df[datetime_col])
            df['price_per_kwh'] = df[price_col]
            
            output_file = fetcher.data_dir / 'variable_pricing.csv'
            df[['datetime', 'price_per_kwh']].to_csv(output_file, index=False)
            print(f"Converted data saved to {output_file}")
            
        except Exception as e:
            print(f"Error loading CSV file: {e}")
            
    else:
        print("Invalid option selected")
        
    print("\nDone! You can now use the pricing data with energy_pricing_analyzer.py")

if __name__ == "__main__":
    main()