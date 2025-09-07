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
#   "pyyaml",
#   "websocket-client",
# ]
# ///

import json
import ssl
import sys
import websocket
import yaml
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional, Tuple

import pandas as pd
import requests


class HomeAssistantDataFetcher:
    def __init__(self, ha_url: str, token: str):
        """
        Initialize Home Assistant data fetcher

        Args:
            ha_url: Your Home Assistant URL (e.g., http://homeassistant.local:8123)
            token: Long-lived access token from Home Assistant
        """
        self.ha_url = ha_url.rstrip("/")
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        self.data_dir = Path("./data")
        self.data_dir.mkdir(exist_ok=True)

    def get_statistics(
        self,
        entity_id: str,
        start_date: str,
        end_date: str = None,
        period: str = "hour",
    ) -> pd.DataFrame:
        """
        Fetch statistics for an entity from Home Assistant

        Args:
            entity_id: The sensor entity ID (e.g., sensor.electricity_meter_energy_consumption)
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format (optional, defaults to today)
        """
        if end_date is None:
            end_date = datetime.now().strftime("%Y-%m-%d")

        # Convert dates to timestamps
        start_ts = pd.Timestamp(start_date).isoformat()
        end_ts = (pd.Timestamp(end_date) + timedelta(days=1)).isoformat()

        print(f"Fetching statistics for {entity_id} from {start_date} to {end_date}...")

        try:
            # Parse URL to get WebSocket URL
            ws_url = (
                self.ha_url.replace("http://", "ws://").replace("https://", "wss://")
                + "/api/websocket"
            )

            # Create WebSocket connection
            ws = websocket.create_connection(
                ws_url,
                sslopt={"cert_reqs": ssl.CERT_NONE}
                if ws_url.startswith("wss://")
                else None,
            )

            # Read auth required message
            auth_msg = json.loads(ws.recv())
            if auth_msg["type"] != "auth_required":
                ws.close()
                return None

            # Send authentication
            ws.send(
                json.dumps(
                    {
                        "type": "auth",
                        "access_token": self.headers["Authorization"].replace(
                            "Bearer ", ""
                        ),
                    }
                )
            )

            # Read auth result
            auth_result = json.loads(ws.recv())
            if auth_result["type"] != "auth_ok":
                ws.close()
                return None

            # Send recorder/statistics_during_period command
            ws.send(
                json.dumps(
                    {
                        "id": 1,
                        "type": "recorder/statistics_during_period",
                        "start_time": start_ts,
                        "end_time": end_ts,
                        "statistic_ids": [entity_id],
                        "period": period,
                    }
                )
            )

            # Read response
            response = json.loads(ws.recv())
            ws.close()

            if not response.get("success", False):
                print(
                    f"Failed to get statistics: {response.get('error', {}).get('message', 'Unknown error')}"
                )
                return None

            data = response.get("result", {})

            if entity_id not in data:
                print("No statistics data returned")
                return None

            # Parse statistics data
            records = []
            for stat in data[entity_id]:
                # Use 'change' field for hourly consumption, convert timestamp from milliseconds
                if "change" in stat and stat["change"] is not None:
                    records.append(
                        {
                            "datetime": pd.to_datetime(stat["start"], unit="ms"),
                            "value": float(stat["change"]),
                        }
                    )

            if not records:
                print("No valid statistics records found")
                return None

            df = pd.DataFrame(records)
            df = df.sort_values("datetime")

            print(f"Fetched {len(df)} statistics records")
            return df

        except requests.exceptions.RequestException as e:
            print(f"Error fetching data from Home Assistant: {e}")
            return None

    def get_multiple_sensors_usage(
        self, sensor_configs: List[Dict], start_date: str, end_date: str = None
    ) -> pd.DataFrame:
        """
        Fetch and merge data from multiple sensors

        Args:
            sensor_configs: List of sensor configurations
            start_date: Start date for all sensors
            end_date: End date for all sensors
        """
        all_data = []

        for config in sensor_configs:
            entity_id = config["entity_id"]
            sensor_start = config.get("start_date", start_date)
            sensor_end = config.get("end_date", end_date)

            print(f"\nFetching {entity_id}...")
            df = self.get_statistics(entity_id, sensor_start, sensor_end)

            if df is not None:
                df["sensor"] = entity_id
                df["tariff"] = config.get("tariff", "all")
                all_data.append(df)

        if not all_data:
            print("No data retrieved from any sensor")
            return None

        # Combine all sensor data
        combined = pd.concat(all_data, ignore_index=True)
        combined = combined.sort_values("datetime")

        # Process combined data
        print(f"\nProcessing {len(combined)} total records...")

        # Group by datetime only, sum all consumption from different sensors
        grouped = (
            combined.groupby("datetime")
            .agg(
                {
                    "value": "sum",  # Sum consumption from all sensors (tariff 1 + tariff 2)
                    "sensor": "first",
                }
            )
            .reset_index()
        )
        grouped["tariff"] = "all"  # Single combined tariff

        # Calculate consumption for each tariff
        tariff_data = []
        for tariff in grouped["tariff"].unique():
            tariff_df = grouped[grouped["tariff"] == tariff].copy()
            tariff_df = tariff_df.sort_values("datetime")

            print(f"  Processing {tariff} tariff: {len(tariff_df)} records")
            print(
                f"    Date range: {tariff_df['datetime'].min()} to {tariff_df['datetime'].max()}"
            )
            print(
                f"    Value range: {tariff_df['value'].min():.2f} to {tariff_df['value'].max():.2f}"
            )

            # Statistics API already gives us hourly consumption in 'change' field
            tariff_df["consumption"] = tariff_df["value"]

            # Debug consumption values
            positive_consumption = tariff_df[tariff_df["consumption"] > 0]
            negative_consumption = tariff_df[tariff_df["consumption"] < 0]
            zero_consumption = tariff_df[tariff_df["consumption"] == 0]

            print(f"    Positive consumption records: {len(positive_consumption)}")
            print(f"    Zero consumption records: {len(zero_consumption)}")
            print(
                f"    Negative consumption records: {len(negative_consumption)} (corrections)"
            )

            if len(negative_consumption) > 0:
                print(
                    f"    Largest negative values: {negative_consumption['consumption'].nsmallest(3).tolist()}"
                )

            # Keep all values including negative corrections and zeros
            tariff_df = tariff_df.dropna(subset=["consumption"])

            print(f"    Records after filtering: {len(tariff_df)}")

            tariff_df["tariff"] = tariff
            tariff_data.append(tariff_df[["datetime", "consumption", "tariff"]])

        # Combine all tariffs
        final_df = pd.concat(tariff_data, ignore_index=True)
        final_df = final_df.set_index("datetime")

        # Sum all consumption together (no tariff separation for variable pricing)
        hourly = pd.DataFrame(
            {"usage_kwh": final_df["consumption"].resample("h").sum()}
        )

        # Remove zero consumption hours
        hourly = hourly[hourly["usage_kwh"] > 0]

        print(f"Processed to {len(hourly)} hourly records")
        print(f"Total consumption: {hourly['usage_kwh'].sum():.2f} kWh")

        return hourly.reset_index()

    def get_energy_dashboard_config(self) -> Dict:
        """
        Get energy dashboard configuration using WebSocket API
        Energy configuration is only accessible via WebSocket, not REST API
        """

        # Parse URL to get WebSocket URL
        ws_url = (
            self.ha_url.replace("http://", "ws://").replace("https://", "wss://")
            + "/api/websocket"
        )

        try:
            # Create WebSocket connection
            ws = websocket.create_connection(
                ws_url,
                sslopt={"cert_reqs": ssl.CERT_NONE}
                if ws_url.startswith("wss://")
                else None,
            )

            # Read auth required message
            auth_msg = json.loads(ws.recv())
            if auth_msg["type"] != "auth_required":
                ws.close()
                print(f"Unexpected auth message: {auth_msg}")
                return {"configured_sensors": [], "full_config": {}}

            # Send authentication
            ws.send(
                json.dumps(
                    {
                        "type": "auth",
                        "access_token": self.headers["Authorization"].replace(
                            "Bearer ", ""
                        ),
                    }
                )
            )

            # Read auth result
            auth_result = json.loads(ws.recv())
            if auth_result["type"] != "auth_ok":
                ws.close()
                print(f"Authentication failed: {auth_result}")
                return {"configured_sensors": [], "full_config": {}}

            # Send energy/get_prefs command
            ws.send(json.dumps({"id": 1, "type": "energy/get_prefs"}))

            # Read response
            response = json.loads(ws.recv())
            ws.close()

            if not response.get("success", False):
                print(
                    f"Failed to get energy preferences: {response.get('error', {}).get('message', 'Unknown error')}"
                )
                return {"configured_sensors": [], "full_config": {}}

            config = response.get("result", {})

            # Extract grid consumption sensors
            sensors = []
            if "energy_sources" in config:
                for source in config["energy_sources"]:
                    if source.get("type") == "grid":
                        # Get all grid consumption sensors - we'll sum them together
                        for flow in source.get("flow_from", []):
                            if "stat_energy_from" in flow:
                                sensors.append(
                                    {
                                        "entity_id": flow["stat_energy_from"],
                                        "type": "grid_consumption",
                                        "tariff": "all",  # Sum all tariffs for variable pricing
                                    }
                                )

            return {"configured_sensors": sensors, "full_config": config}

        except Exception as e:
            print(f"Could not fetch energy dashboard config via WebSocket: {e}")
            print(f"Make sure energy dashboard is configured at {self.ha_url}/energy")
            return {"configured_sensors": [], "full_config": {}}


def main():
    print("Home Assistant Energy Data Fetcher")
    print("=" * 60)

    # Check for saved config
    config_file = Path("./data/ha_config.yaml")
    if config_file.exists():
        print("\nFound saved configuration.")
        use_saved = input("Use saved configuration? (y/n): ").strip().lower()
        if use_saved == "y":
            with open(config_file, "r") as f:
                saved_config = yaml.safe_load(f)
                ha_url = saved_config.get("ha_url")
                token = saved_config.get("token")
        else:
            ha_url = None
            token = None
    else:
        ha_url = None
        token = None

    if not ha_url or not token:
        print("\nPlease provide your Home Assistant details:")
        print("(You can find your long-lived access token in Home Assistant")
        print(" under your profile > Security > Long-Lived Access Tokens)")
        print()

        ha_url = input("Home Assistant URL (e.g., http://192.168.1.100:8123): ").strip()
        token = input("Long-lived access token: ").strip()

        # Save config for future use
        save_config = (
            input("\nSave configuration for future use? (y/n): ").strip().lower()
        )
        if save_config == "y":
            Path("./data").mkdir(exist_ok=True)
            with open(config_file, "w") as f:
                yaml.dump({"ha_url": ha_url, "token": token}, f)
            print("Configuration saved.")

    fetcher = HomeAssistantDataFetcher(ha_url, token)

    # Try to get energy dashboard config first
    print("\nChecking energy dashboard configuration...")
    energy_config = fetcher.get_energy_dashboard_config()
    sensor_configs = energy_config.get("configured_sensors", [])

    if not sensor_configs:
        print("\nERROR: No sensors found in energy dashboard configuration.")
        print("Please configure your energy dashboard in Home Assistant first:")
        print("  Settings -> Dashboards -> Energy -> Add Grid Consumption")
        sys.exit(1)

    print(f"\nFound {len(sensor_configs)} sensors in energy dashboard:")
    for i, sensor in enumerate(sensor_configs, 1):
        tariff_label = (
            f" ({sensor['tariff']} tariff)" if sensor["tariff"] != "all" else ""
        )
        print(f"  {sensor['entity_id']}{tariff_label}")

    # Get date range (default: 6 months from today)
    default_end = datetime.now().strftime("%Y-%m-%d")
    default_start = (datetime.now() - timedelta(days=180)).strftime("%Y-%m-%d")

    print("\nDate range for data extraction:")
    start_date = (
        input(f"Start date (YYYY-MM-DD, default: {default_start}): ").strip()
        or default_start
    )
    end_date = (
        input(f"End date (YYYY-MM-DD, default: {default_end}): ").strip() or default_end
    )

    # Fetch data
    print("\nFetching data...")
    df = fetcher.get_multiple_sensors_usage(sensor_configs, start_date, end_date)
    if df is not None:
        # Save to CSV
        output_file = fetcher.data_dir / "usage_data.csv"
        df.to_csv(output_file, index=False)
        print(f"Data saved to {output_file}")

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
