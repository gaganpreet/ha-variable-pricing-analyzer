#!/usr/bin/env python3
"""
Energy Pricing Analyzer for Home Assistant
Compares historical energy usage with variable vs fixed pricing
"""

# /// script
# requires-python = ">=3.9"
# dependencies = [
#   "pandas",
#   "matplotlib",
#   "seaborn",
#   "requests",
#   "python-dateutil",
#   "openpyxl",
# ]
# ///

import argparse
import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import requests
import sys
import warnings
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple, Optional

warnings.filterwarnings("ignore")


class EnergyPricingAnalyzer:
    def __init__(self, data_dir: str = "./data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(exist_ok=True)
        self.usage_data = None
        self.pricing_data = None

    def detect_and_exclude_gaps(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Detect gaps in hourly data and exclude entire days with missing hours

        Args:
            df: DataFrame with datetime index

        Returns:
            DataFrame with complete days only
        """
        if df.empty:
            return df

        # Create expected hourly range
        expected_range = pd.date_range(
            start=df.index.min(), end=df.index.max(), freq="H"
        )

        # Find missing timestamps
        missing_timestamps = expected_range.difference(df.index)

        if len(missing_timestamps) == 0:
            print("✓ No gaps detected in usage data")
            return df

        # Group missing timestamps by date to identify incomplete days
        missing_dates = set(missing_timestamps.date)
        print(f"⚠ Found gaps affecting {len(missing_dates)} days:")

        for date in sorted(missing_dates):
            missing_hours_for_date = [
                ts for ts in missing_timestamps if ts.date() == date
            ]
            print(f"  - {date}: {len(missing_hours_for_date)} missing hours")

        # Exclude entire days that have any missing hours
        complete_days_mask = ~pd.Series(df.index.date, index=df.index).isin(
            missing_dates
        )
        clean_df = df.loc[complete_days_mask]

        excluded_days = len(missing_dates)
        total_days = (df.index.max() - df.index.min()).days + 1
        completeness_pct = ((total_days - excluded_days) / total_days) * 100

        print(f"📊 Excluded {excluded_days} incomplete days")
        print(
            f"📊 Analysis based on {completeness_pct:.1f}% complete data ({total_days - excluded_days}/{total_days} days)"
        )

        return clean_df

    def load_home_assistant_data(self, csv_file: str) -> pd.DataFrame:
        """
        Load energy usage data exported from Home Assistant.
        Expected format: CSV with columns 'datetime' and 'usage_kwh'
        """
        print(f"Loading Home Assistant data from {csv_file}...")
        df = pd.read_csv(csv_file, parse_dates=["datetime"])
        df = df.set_index("datetime")
        df = df.sort_index()

        # Resample to hourly if needed
        if len(df) > 8760:  # More than hourly data for a year
            df = df.resample("h").sum()

        # Detect and exclude days with gaps
        df = self.detect_and_exclude_gaps(df)

        self.usage_data = df
        print(f"Loaded {len(df)} records from {df.index[0]} to {df.index[-1]}")
        return df

    def load_json_usage_data(self, json_file: str) -> pd.DataFrame:
        """
        Alternative: Load energy usage data from JSON format
        """
        print(f"Loading usage data from JSON {json_file}...")
        with open(json_file, "r") as f:
            data = json.load(f)

        df = pd.DataFrame(data)
        df["datetime"] = pd.to_datetime(df["datetime"])
        df = df.set_index("datetime")
        df = df.sort_index()

        self.usage_data = df
        print(f"Loaded {len(df)} records")
        return df

    def load_variable_pricing_data(self, csv_file: str) -> pd.DataFrame:
        """
        Load historical variable pricing data.
        Expected format: CSV with columns 'datetime' and 'price_per_kwh'
        """
        print(f"Loading variable pricing data from {csv_file}...")
        df = pd.read_csv(csv_file, parse_dates=["datetime"])
        df = df.set_index("datetime")
        df = df.sort_index()

        self.pricing_data = df
        print(f"Loaded pricing data from {df.index[0]} to {df.index[-1]}")
        return df

    def fetch_energyzero_data(
        self, start_date: str, end_date: str, include_vat: bool = True
    ) -> pd.DataFrame:
        """
        Fetch day-ahead electricity prices from EnergyZero API with intelligent caching

        Args:
            start_date: Start date YYYY-MM-DD
            end_date: End date YYYY-MM-DD
            include_vat: Include VAT/BTW in prices (default: True)
        """
        output_file = self.data_dir / "energyzero_pricing.csv"

        # Check if we have cached data that covers the requested period
        cached_data = None
        if output_file.exists():
            try:
                cached_data = pd.read_csv(output_file)
                cached_data["datetime"] = pd.to_datetime(cached_data["datetime"])
                cached_data = cached_data.set_index("datetime").sort_index()

                cached_start = cached_data.index.min().strftime("%Y-%m-%d")
                cached_end = cached_data.index.max().strftime("%Y-%m-%d")

                # Check if cached data covers requested period
                if cached_start <= start_date and cached_end >= end_date:
                    # Filter to requested period and return
                    mask = (
                        cached_data.index.date >= pd.Timestamp(start_date).date()
                    ) & (cached_data.index.date <= pd.Timestamp(end_date).date())
                    filtered_data = cached_data.loc[mask]

                    print(
                        f"Using cached EnergyZero data ({len(filtered_data)} records)"
                    )
                    print(f"Cached data covers: {cached_start} to {cached_end}")
                    print(
                        f"Average price: {filtered_data['price_per_kwh'].mean():.4f} EUR/kWh"
                    )

                    self.pricing_data = filtered_data
                    return filtered_data
                else:
                    print(
                        f"Cached data ({cached_start} to {cached_end}) doesn't cover requested period ({start_date} to {end_date})"
                    )
                    # Expand date range to include existing data to avoid gaps
                    start_date = min(start_date, cached_start)
                    end_date = max(end_date, cached_end)
                    print(f"Fetching expanded range: {start_date} to {end_date}")

            except Exception as e:
                print(f"Error reading cached data: {e}")
                cached_data = None

        print(f"Fetching EnergyZero pricing data from {start_date} to {end_date}...")

        base_url = "https://api.energyzero.nl/v1/energyprices"

        try:
            # Convert dates to required format
            start_dt = pd.Timestamp(start_date).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            end_dt = pd.Timestamp(end_date + " 23:59:59").strftime(
                "%Y-%m-%dT%H:%M:%S.999Z"
            )

            params = {
                "fromDate": start_dt,
                "tillDate": end_dt,
                "interval": 4,  # Hourly data
                "usageType": 1,  # Electricity
                "inclBtw": str(include_vat).lower(),
            }

            response = requests.get(base_url, params=params)
            response.raise_for_status()
            data = response.json()

            if "Prices" not in data or not data["Prices"]:
                print("No pricing data returned from EnergyZero API")
                return None

            # Parse the pricing data
            records = []
            for price_entry in data["Prices"]:
                records.append(
                    {
                        "datetime": pd.to_datetime(price_entry["readingDate"]),
                        "price_per_kwh": float(price_entry["price"]),
                    }
                )

            df = pd.DataFrame(records)
            df = df.sort_values("datetime").set_index("datetime")

            print(f"Fetched {len(df)} hourly EnergyZero price records")
            print(f"Average price: {df['price_per_kwh'].mean():.4f} EUR/kWh")

            # Save to file (overwrites with expanded dataset)
            df.reset_index().to_csv(output_file, index=False)
            print(f"EnergyZero pricing data saved to {output_file}")

            self.pricing_data = df
            return df

        except requests.exceptions.RequestException as e:
            print(f"Error fetching EnergyZero data: {e}")
            return None

    def generate_sample_data(
        self, start_date: str = "2024-01-01", end_date: str = "2024-12-31"
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """
        Generate sample data for demonstration purposes
        """
        print("Generating sample data for demonstration...")

        # Generate hourly timestamps
        date_range = pd.date_range(start=start_date, end=end_date, freq="h")

        # Generate usage data (typical household pattern)
        np.random.seed(42)
        hours = np.array([d.hour for d in date_range])
        days = np.array([d.dayofweek for d in date_range])
        months = np.array([d.month for d in date_range])

        # Base usage pattern (higher in morning and evening)
        base_usage = np.where(
            (hours >= 6) & (hours <= 9),
            1.5,  # Morning peak
            np.where(
                (hours >= 17) & (hours <= 22),
                2.0,  # Evening peak
                np.where(
                    (hours >= 23) | (hours <= 5),
                    0.3,  # Night low
                    0.8,  # Daytime moderate
                ),
            ),
        )

        # Add weekend effect
        weekend_factor = np.where(days >= 5, 1.2, 1.0)

        # Add seasonal effect (higher in winter)
        seasonal_factor = 1 + 0.3 * np.cos(2 * np.pi * (months - 1) / 12)

        # Add random variation
        random_factor = np.random.normal(1.0, 0.2, len(date_range))

        # Calculate final usage
        usage_kwh = base_usage * weekend_factor * seasonal_factor * random_factor
        usage_kwh = np.maximum(usage_kwh, 0.1)  # Ensure positive values

        usage_df = pd.DataFrame({"usage_kwh": usage_kwh}, index=date_range)

        # Generate variable pricing data (typical day-ahead market pattern)
        # Base price with time-of-day variation
        base_price = 0.15  # EUR/kWh

        # Time of day factor
        tod_factor = np.where(
            (hours >= 7) & (hours <= 10),
            1.3,  # Morning peak pricing
            np.where(
                (hours >= 17) & (hours <= 20),
                1.4,  # Evening peak pricing
                np.where(
                    (hours >= 23) | (hours <= 5),
                    0.7,  # Night low pricing
                    1.0,  # Standard daytime
                ),
            ),
        )

        # Add weekly pattern (slightly higher on weekdays)
        weekly_factor = np.where(days < 5, 1.05, 0.95)

        # Add seasonal variation (higher in winter due to demand)
        seasonal_price_factor = 1 + 0.2 * np.cos(2 * np.pi * (months - 1) / 12)

        # Add market volatility
        volatility = np.random.normal(1.0, 0.15, len(date_range))

        # Calculate variable price
        variable_price = (
            base_price * tod_factor * weekly_factor * seasonal_price_factor * volatility
        )
        variable_price = np.maximum(variable_price, 0.01)  # Ensure positive prices

        pricing_df = pd.DataFrame({"price_per_kwh": variable_price}, index=date_range)

        # Save sample data
        usage_df.reset_index().rename(columns={"index": "datetime"}).to_csv(
            self.data_dir / "sample_usage_data.csv", index=False
        )
        pricing_df.reset_index().rename(columns={"index": "datetime"}).to_csv(
            self.data_dir / "sample_variable_pricing.csv", index=False
        )

        print(f"Sample data saved to {self.data_dir}/")

        self.usage_data = usage_df
        self.pricing_data = pricing_df

        return usage_df, pricing_df

    def calculate_costs(self, fixed_rate: float) -> Dict:
        """
        Calculate and compare costs between fixed and variable pricing
        """
        if self.usage_data is None or self.pricing_data is None:
            raise ValueError("Must load usage and pricing data first")

        # Fix timezone issues - make both timezone-naive for comparison
        usage_data = self.usage_data.copy()
        pricing_data = self.pricing_data.copy()

        # Convert both to timezone-naive
        if hasattr(usage_data.index, "tz") and usage_data.index.tz is not None:
            usage_data.index = usage_data.index.tz_localize(None)
        if hasattr(pricing_data.index, "tz") and pricing_data.index.tz is not None:
            pricing_data.index = pricing_data.index.tz_localize(None)

        # Align data
        common_index = usage_data.index.intersection(pricing_data.index)
        usage = usage_data.loc[common_index, "usage_kwh"]
        variable_price = pricing_data.loc[common_index, "price_per_kwh"]

        # Calculate costs
        variable_cost = (usage * variable_price).sum()
        fixed_cost = (usage * fixed_rate).sum()

        # Calculate monthly breakdown
        monthly_usage = usage.resample("M").sum()
        monthly_variable_cost = (usage * variable_price).resample("M").sum()
        monthly_fixed_cost = (usage * fixed_rate).resample("M").sum()

        # Calculate statistics
        results = {
            "total_usage_kwh": usage.sum(),
            "fixed_rate": fixed_rate,
            "fixed_total_cost": fixed_cost,
            "variable_total_cost": variable_cost,
            "savings_with_variable": fixed_cost - variable_cost,
            "savings_percentage": ((fixed_cost - variable_cost) / fixed_cost) * 100,
            "average_variable_rate": variable_price.mean(),
            "min_variable_rate": variable_price.min(),
            "max_variable_rate": variable_price.max(),
            "monthly_breakdown": pd.DataFrame(
                {
                    "usage_kwh": monthly_usage,
                    "fixed_cost": monthly_fixed_cost,
                    "variable_cost": monthly_variable_cost,
                    "savings": monthly_fixed_cost - monthly_variable_cost,
                }
            ),
        }

        return results

    def optimize_usage_timing(self) -> Dict:
        """
        Analyze potential savings by shifting flexible loads to low-price periods
        """
        if self.usage_data is None or self.pricing_data is None:
            raise ValueError("Must load usage and pricing data first")

        # Fix timezone issues - make both timezone-naive for comparison
        usage_data = self.usage_data.copy()
        pricing_data = self.pricing_data.copy()

        # Convert both to timezone-naive
        if hasattr(usage_data.index, "tz") and usage_data.index.tz is not None:
            usage_data.index = usage_data.index.tz_localize(None)
        if hasattr(pricing_data.index, "tz") and pricing_data.index.tz is not None:
            pricing_data.index = pricing_data.index.tz_localize(None)

        # Identify low and high price periods
        price_percentiles = pricing_data["price_per_kwh"].quantile([0.25, 0.75])
        low_price_threshold = price_percentiles[0.25]
        high_price_threshold = price_percentiles[0.75]

        # Calculate average usage during different price periods
        common_index = usage_data.index.intersection(pricing_data.index)

        low_price_hours = (
            pricing_data.loc[common_index, "price_per_kwh"] <= low_price_threshold
        )
        high_price_hours = (
            pricing_data.loc[common_index, "price_per_kwh"] >= high_price_threshold
        )

        avg_usage_low_price = usage_data.loc[
            common_index[low_price_hours], "usage_kwh"
        ].mean()
        avg_usage_high_price = usage_data.loc[
            common_index[high_price_hours], "usage_kwh"
        ].mean()

        # Estimate potential savings from load shifting (assuming 20% of high-price usage is flexible)
        flexible_load_percentage = 0.2
        flexible_load = (
            usage_data.loc[common_index[high_price_hours], "usage_kwh"].sum()
            * flexible_load_percentage
        )

        avg_high_price = pricing_data.loc[
            common_index[high_price_hours], "price_per_kwh"
        ].mean()
        avg_low_price = pricing_data.loc[
            common_index[low_price_hours], "price_per_kwh"
        ].mean()

        potential_savings = flexible_load * (avg_high_price - avg_low_price)

        return {
            "low_price_threshold": low_price_threshold,
            "high_price_threshold": high_price_threshold,
            "avg_usage_low_price_hours": avg_usage_low_price,
            "avg_usage_high_price_hours": avg_usage_high_price,
            "flexible_load_kwh": flexible_load,
            "potential_annual_savings": potential_savings,
        }

    def generate_report(self, fixed_rate: float, output_file: str = None):
        """
        Generate comprehensive analysis report
        """
        results = self.calculate_costs(fixed_rate)
        optimization = self.optimize_usage_timing()

        # Create visualizations
        fig, axes = plt.subplots(3, 2, figsize=(15, 12))
        fig.suptitle("Energy Pricing Analysis Report", fontsize=16, fontweight="bold")

        # 1. Monthly cost comparison
        ax = axes[0, 0]
        monthly = results["monthly_breakdown"]
        x = range(len(monthly))
        width = 0.35
        ax.bar(
            [i - width / 2 for i in x],
            monthly["fixed_cost"],
            width,
            label="Fixed Rate",
            alpha=0.8,
        )
        ax.bar(
            [i + width / 2 for i in x],
            monthly["variable_cost"],
            width,
            label="Variable Rate",
            alpha=0.8,
        )
        ax.set_xlabel("Month")
        ax.set_ylabel("Cost (EUR)")
        ax.set_title("Monthly Cost Comparison")
        ax.set_xticks(x)
        ax.set_xticklabels([d.strftime("%b") for d in monthly.index])
        ax.legend()
        ax.grid(True, alpha=0.3)

        # 2. Cumulative savings
        ax = axes[0, 1]
        cumulative_savings = monthly["savings"].cumsum()
        ax.plot(
            cumulative_savings.index, cumulative_savings.values, marker="o", linewidth=2
        )
        ax.fill_between(
            cumulative_savings.index, 0, cumulative_savings.values, alpha=0.3
        )
        ax.set_xlabel("Month")
        ax.set_ylabel("Cumulative Savings (EUR)")
        ax.set_title("Cumulative Savings with Variable Pricing")
        ax.grid(True, alpha=0.3)
        ax.axhline(y=0, color="r", linestyle="--", alpha=0.5)

        # 3. Hourly price distribution
        ax = axes[1, 0]
        ax.hist(
            self.pricing_data["price_per_kwh"], bins=50, alpha=0.7, edgecolor="black"
        )
        ax.axvline(
            fixed_rate, color="r", linestyle="--", label=f"Fixed Rate: {fixed_rate:.3f}"
        )
        ax.axvline(
            results["average_variable_rate"],
            color="g",
            linestyle="--",
            label=f"Avg Variable: {results['average_variable_rate']:.3f}",
        )
        ax.set_xlabel("Price per kWh (EUR)")
        ax.set_ylabel("Frequency (hours)")
        ax.set_title("Price Distribution")
        ax.legend()
        ax.grid(True, alpha=0.3)

        # 4. Usage vs Price correlation
        ax = axes[1, 1]
        common_index = self.usage_data.index.intersection(self.pricing_data.index)
        daily_usage = self.usage_data.loc[common_index, "usage_kwh"].resample("D").sum()
        daily_price = (
            self.pricing_data.loc[common_index, "price_per_kwh"].resample("D").mean()
        )

        ax.scatter(daily_price, daily_usage, alpha=0.5)
        ax.set_xlabel("Average Daily Price (EUR/kWh)")
        ax.set_ylabel("Daily Usage (kWh)")
        ax.set_title("Usage vs Price Correlation")
        ax.grid(True, alpha=0.3)

        # 5. Time-of-day usage pattern
        ax = axes[2, 0]
        hourly_avg_usage = self.usage_data.groupby(self.usage_data.index.hour)[
            "usage_kwh"
        ].mean()
        hourly_avg_price = self.pricing_data.groupby(self.pricing_data.index.hour)[
            "price_per_kwh"
        ].mean()

        ax2 = ax.twinx()
        ax.bar(
            hourly_avg_usage.index,
            hourly_avg_usage.values,
            alpha=0.7,
            label="Avg Usage",
        )
        ax2.plot(
            hourly_avg_price.index,
            hourly_avg_price.values,
            "r-",
            linewidth=2,
            label="Avg Price",
        )

        ax.set_xlabel("Hour of Day")
        ax.set_ylabel("Average Usage (kWh)", color="b")
        ax2.set_ylabel("Average Price (EUR/kWh)", color="r")
        ax.set_title("Daily Usage and Price Patterns")
        ax.grid(True, alpha=0.3)

        # 6. Summary statistics
        ax = axes[2, 1]
        ax.axis("off")

        summary_text = f"""
        COST COMPARISON SUMMARY
        
        Fixed Rate: {fixed_rate:.4f} EUR/kWh
        Average Variable Rate: {results["average_variable_rate"]:.4f} EUR/kWh
        
        Total Energy Usage: {results["total_usage_kwh"]:.1f} kWh
        
        Fixed Rate Total Cost: {results["fixed_total_cost"]:.2f} EUR
        Variable Rate Total Cost: {results["variable_total_cost"]:.2f} EUR
        
        {"SAVINGS" if results["savings_with_variable"] > 0 else "ADDITIONAL COST"} with Variable: 
        {abs(results["savings_with_variable"]):.2f} EUR ({abs(results["savings_percentage"]):.1f}%)
        
        Recommendation: {"SWITCH to Variable" if results["savings_with_variable"] > 0 else "STAY with Fixed"}
        
        Load Shifting Opportunity:
        Potential Additional Savings: {optimization["potential_annual_savings"]:.2f} EUR/year
        (By shifting {optimization["flexible_load_kwh"]:.1f} kWh to low-price hours)
        """

        ax.text(
            0.1,
            0.5,
            summary_text,
            transform=ax.transAxes,
            fontsize=10,
            verticalalignment="center",
            bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.5),
        )

        plt.tight_layout()

        if output_file:
            plt.savefig(output_file, dpi=300, bbox_inches="tight")
            print(f"Report saved to {output_file}")

        plt.show()

        # Print summary to console
        print("\n" + "=" * 60)
        print("ANALYSIS RESULTS")
        print("=" * 60)
        print(f"Total Usage: {results['total_usage_kwh']:.1f} kWh")
        print(f"Fixed Rate Cost: {results['fixed_total_cost']:.2f} EUR")
        print(f"Variable Rate Cost: {results['variable_total_cost']:.2f} EUR")
        print(
            f"Savings with Variable: {results['savings_with_variable']:.2f} EUR ({results['savings_percentage']:.1f}%)"
        )
        print(
            f"\nRecommendation: {'SWITCH to Variable Pricing' if results['savings_with_variable'] > 0 else 'STAY with Fixed Rate'}"
        )
        print(
            f"\nPotential additional savings from load shifting: {optimization['potential_annual_savings']:.2f} EUR/year"
        )

        return results


def main():
    parser = argparse.ArgumentParser(
        description="Energy Pricing Analyzer for Home Assistant",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--fixed-rate",
        type=float,
        default=0.18,
        help="Your fixed energy rate in EUR/kWh",
    )
    parser.add_argument(
        "--output-dir", type=str, default="./data", help="Directory for output files"
    )
    parser.add_argument(
        "--no-vat",
        action="store_true",
        help="Exclude VAT/BTW from EnergyZero pricing data",
    )

    args = parser.parse_args()

    print("Energy Pricing Analyzer for Home Assistant")
    print("=" * 60)

    analyzer = EnergyPricingAnalyzer(args.output_dir)

    # Check for real data files first
    usage_file = analyzer.data_dir / "usage_data.csv"
    energyzero_file = analyzer.data_dir / "energyzero_pricing.csv"
    sample_usage_file = analyzer.data_dir / "sample_usage_data.csv"
    sample_pricing_file = analyzer.data_dir / "sample_variable_pricing.csv"

    if usage_file.exists():
        print("\nUsing real Home Assistant usage data...")
        usage_df = analyzer.load_home_assistant_data(str(usage_file))

        # Get usage date range
        start_date = usage_df.index.min().strftime("%Y-%m-%d")
        end_date = usage_df.index.max().strftime("%Y-%m-%d")

        if energyzero_file.exists():
            print("Found existing EnergyZero pricing data...")
            pricing_df = analyzer.load_variable_pricing_data(str(energyzero_file))

            # Check if pricing data covers usage period
            pricing_start = pricing_df.index.min().strftime("%Y-%m-%d")
            pricing_end = pricing_df.index.max().strftime("%Y-%m-%d")

            if pricing_start <= start_date and pricing_end >= end_date:
                print("Pricing data covers usage period.")
            else:
                print(
                    f"Pricing data ({pricing_start} to {pricing_end}) doesn't fully cover usage period ({start_date} to {end_date})"
                )
                print("Fetching fresh pricing data...")
                pricing_df = analyzer.fetch_energyzero_data(
                    start_date, end_date, include_vat=not args.no_vat
                )
        else:
            print(
                f"Automatically fetching EnergyZero pricing for usage period: {start_date} to {end_date}"
            )
            pricing_df = analyzer.fetch_energyzero_data(
                start_date, end_date, include_vat=not args.no_vat
            )

        if pricing_df is None:
            print("Failed to get pricing data. Exiting.")
            sys.exit(1)
    elif not sample_usage_file.exists() or not sample_pricing_file.exists():
        print("\nNo data files found. Generating sample data for demonstration...")
        usage_df, pricing_df = analyzer.generate_sample_data()
    else:
        print("\nUsing existing sample data files...")
        usage_df = analyzer.load_home_assistant_data(str(sample_usage_file))
        pricing_df = analyzer.load_variable_pricing_data(str(sample_pricing_file))

    # Use fixed rate from command line arguments
    FIXED_RATE = args.fixed_rate

    print(f"\nAnalyzing with fixed rate: {FIXED_RATE:.4f} EUR/kWh")
    print("-" * 60)

    # Generate report
    results = analyzer.generate_report(
        fixed_rate=FIXED_RATE,
        output_file=str(analyzer.data_dir / "analysis_report.png"),
    )

    # Save detailed results to Excel
    excel_file = analyzer.data_dir / "detailed_analysis.xlsx"
    with pd.ExcelWriter(excel_file) as writer:
        results["monthly_breakdown"].to_excel(writer, sheet_name="Monthly Breakdown")

        # Add usage statistics
        usage_stats = pd.DataFrame(
            {
                "Metric": [
                    "Total Usage (kWh)",
                    "Average Daily Usage (kWh)",
                    "Peak Usage (kWh)",
                    "Min Usage (kWh)",
                ],
                "Value": [
                    usage_df["usage_kwh"].sum(),
                    usage_df["usage_kwh"].resample("D").sum().mean(),
                    usage_df["usage_kwh"].max(),
                    usage_df["usage_kwh"].min(),
                ],
            }
        )
        usage_stats.to_excel(writer, sheet_name="Usage Statistics", index=False)

        # Add pricing statistics
        pricing_stats = pd.DataFrame(
            {
                "Metric": [
                    "Average Variable Price",
                    "Min Variable Price",
                    "Max Variable Price",
                    "Fixed Rate",
                    "Price Volatility (StdDev)",
                ],
                "Value": [
                    pricing_df["price_per_kwh"].mean(),
                    pricing_df["price_per_kwh"].min(),
                    pricing_df["price_per_kwh"].max(),
                    FIXED_RATE,
                    pricing_df["price_per_kwh"].std(),
                ],
            }
        )
        pricing_stats.to_excel(writer, sheet_name="Pricing Statistics", index=False)

    print(f"\nDetailed results saved to {excel_file}")
    print("\nAnalysis complete!")


if __name__ == "__main__":
    main()
