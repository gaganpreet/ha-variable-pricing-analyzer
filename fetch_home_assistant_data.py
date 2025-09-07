#!/usr/bin/env python3
"""
Helper script to fetch energy usage data from Home Assistant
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
import sys

class HomeAssistantDataFetcher:
    def __init__(self, ha_url: str, token: str):
        """
        Initialize Home Assistant data fetcher
        
        Args:
            ha_url: Your Home Assistant URL (e.g., http://homeassistant.local:8123)
            token: Long-lived access token from Home Assistant
        """
        self.ha_url = ha_url.rstrip('/')
        self.headers = {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json'
        }
        
    def get_statistics(self, entity_id: str, start_date: str, end_date: str = None) -> pd.DataFrame:
        """
        Fetch statistics for an entity from Home Assistant
        
        Args:
            entity_id: The sensor entity ID (e.g., sensor.electricity_meter_energy_consumption)
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format (optional, defaults to today)
        """
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
            
        # Convert dates to timestamps
        start_ts = pd.Timestamp(start_date).isoformat()
        end_ts = (pd.Timestamp(end_date) + timedelta(days=1)).isoformat()
        
        # API endpoint for statistics
        url = f"{self.ha_url}/api/history/period/{start_ts}"
        params = {
            'filter_entity_id': entity_id,
            'end_time': end_ts,
            'minimal_response': 'false',
            'no_attributes': 'true'
        }
        
        print(f"Fetching data for {entity_id} from {start_date} to {end_date}...")
        
        try:
            response = requests.get(url, headers=self.headers, params=params)
            response.raise_for_status()
            data = response.json()
            
            if not data or not data[0]:
                print("No data returned from Home Assistant")
                return None
                
            # Parse the data
            records = []
            for entry in data[0]:
                if 'state' in entry and entry['state'] not in ['unknown', 'unavailable']:
                    try:
                        records.append({
                            'datetime': pd.to_datetime(entry['last_changed']),
                            'value': float(entry['state'])
                        })
                    except (ValueError, TypeError):
                        continue
                        
            if not records:
                print("No valid records found")
                return None
                
            df = pd.DataFrame(records)
            df = df.sort_values('datetime')
            
            print(f"Fetched {len(df)} records")
            return df
            
        except requests.exceptions.RequestException as e:
            print(f"Error fetching data from Home Assistant: {e}")
            return None
            
    def get_energy_usage(self, entity_id: str, start_date: str, end_date: str = None,
                        output_file: str = 'data/usage_data.csv') -> pd.DataFrame:
        """
        Fetch energy usage data and format it for the analyzer
        
        Args:
            entity_id: The energy consumption sensor entity ID
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            output_file: Path to save the CSV file
        """
        df = self.get_statistics(entity_id, start_date, end_date)
        
        if df is None:
            return None
            
        # Calculate hourly consumption from cumulative values
        df['usage_kwh'] = df['value'].diff()
        
        # Remove the first row (NaN) and any negative values
        df = df[df['usage_kwh'] > 0].copy()
        
        # Resample to hourly if needed
        df = df.set_index('datetime')
        hourly = df['usage_kwh'].resample('h').sum().reset_index()
        hourly = hourly[hourly['usage_kwh'] > 0]
        
        # Save to CSV
        Path(output_file).parent.mkdir(exist_ok=True)
        hourly.to_csv(output_file, index=False)
        print(f"Data saved to {output_file}")
        
        return hourly
        
    def list_energy_entities(self) -> list:
        """
        List all energy-related entities in Home Assistant
        """
        url = f"{self.ha_url}/api/states"
        
        try:
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            states = response.json()
            
            # Filter for energy-related entities
            energy_entities = []
            keywords = ['energy', 'power', 'consumption', 'kwh', 'electricity', 'meter']
            
            for state in states:
                entity_id = state['entity_id']
                if any(keyword in entity_id.lower() for keyword in keywords):
                    energy_entities.append({
                        'entity_id': entity_id,
                        'name': state.get('attributes', {}).get('friendly_name', entity_id),
                        'state': state.get('state', 'unknown'),
                        'unit': state.get('attributes', {}).get('unit_of_measurement', '')
                    })
                    
            return energy_entities
            
        except requests.exceptions.RequestException as e:
            print(f"Error listing entities: {e}")
            return []

def main():
    print("Home Assistant Energy Data Fetcher")
    print("="*60)
    
    # Configuration
    print("\nPlease provide your Home Assistant details:")
    print("(You can find your long-lived access token in Home Assistant")
    print(" under your profile > Security > Long-Lived Access Tokens)")
    print()
    
    ha_url = input("Home Assistant URL (e.g., http://192.168.1.100:8123): ").strip()
    token = input("Long-lived access token: ").strip()
    
    fetcher = HomeAssistantDataFetcher(ha_url, token)
    
    # List available entities
    print("\nSearching for energy-related entities...")
    entities = fetcher.list_energy_entities()
    
    if not entities:
        print("No energy entities found or unable to connect to Home Assistant")
        sys.exit(1)
        
    print(f"\nFound {len(entities)} energy-related entities:")
    for i, entity in enumerate(entities, 1):
        print(f"{i}. {entity['entity_id']}")
        print(f"   Name: {entity['name']}")
        print(f"   Current value: {entity['state']} {entity['unit']}")
        print()
        
    # Select entity
    while True:
        try:
            choice = int(input("Select entity number (or 0 to enter manually): "))
            if choice == 0:
                entity_id = input("Enter entity ID manually: ").strip()
                break
            elif 1 <= choice <= len(entities):
                entity_id = entities[choice-1]['entity_id']
                break
            else:
                print("Invalid choice, please try again")
        except ValueError:
            print("Invalid input, please enter a number")
            
    # Get date range
    print("\nDate range for data extraction:")
    start_date = input("Start date (YYYY-MM-DD, default: 2024-01-01): ").strip() or "2024-01-01"
    end_date = input("End date (YYYY-MM-DD, default: today): ").strip() or None
    
    # Fetch data
    print("\nFetching data...")
    df = fetcher.get_energy_usage(entity_id, start_date, end_date)
    
    if df is not None:
        print(f"\nSuccessfully fetched {len(df)} hours of data")
        print(f"Date range: {df['datetime'].min()} to {df['datetime'].max()}")
        print(f"Total consumption: {df['usage_kwh'].sum():.2f} kWh")
        print(f"Average hourly: {df['usage_kwh'].mean():.3f} kWh")
        print("\nData saved to data/usage_data.csv")
        print("You can now run the analyzer with this data!")
    else:
        print("\nFailed to fetch data. Please check your configuration and try again.")

if __name__ == "__main__":
    main()