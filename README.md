# Home Assistant Variable Pricing Analyzer

This tool helps you determine whether switching from a fixed energy contract to variable pricing would be beneficial based on your historical usage patterns.

## Features

- Compares fixed vs variable energy pricing using your actual usage data
- Calculates potential savings or additional costs
- Identifies load-shifting opportunities for additional savings
- Generates comprehensive visual reports
- Provides monthly breakdown and cumulative savings analysis

## Requirements

Python 3.9+ with pip-tools or pipx for inline dependency management.

## Quick Start

### 1. Run with Sample Data (Demo)

```bash
python energy_pricing_analyzer.py
```

This will generate sample data and run the analysis to demonstrate the tool's capabilities.

### 2. Run with Your Own Data

#### Step 1: Export Your Home Assistant Data

From Home Assistant, export your energy usage data. You need:
- **Usage data**: CSV file with columns `datetime` and `usage_kwh`
- **Time period**: Ideally 1 year of hourly data

To export from Home Assistant:
1. Go to Developer Tools > Services
2. Use `recorder.statistics_during_period` service
3. Export your DSMR electricity consumption sensor data
4. Convert to CSV format with required columns

#### Step 2: Obtain Variable Pricing Data

You need historical variable pricing data for your region:
- **Format**: CSV with columns `datetime` and `price_per_kwh`
- **Sources**: 
  - ENTSO-E (for European day-ahead prices)
  - Your energy provider's API
  - Energy market data providers

#### Step 3: Modify the Script

Edit `energy_pricing_analyzer.py` main function:

```python
# Replace these lines:
usage_df = analyzer.load_home_assistant_data('path/to/your/usage_data.csv')
pricing_df = analyzer.load_variable_pricing_data('path/to/your/pricing_data.csv')

# Set your current fixed rate (EUR/kWh)
FIXED_RATE = 0.18  # Your actual fixed rate
```

#### Step 4: Run the Analysis

```bash
python energy_pricing_analyzer.py
```

## Output Files

The analyzer creates:
- `data/analysis_report.png` - Visual report with charts
- `data/detailed_analysis.xlsx` - Excel file with detailed breakdown
- Console output with recommendation

## Data Format Examples

### Usage Data CSV Format
```csv
datetime,usage_kwh
2024-01-01 00:00:00,0.5
2024-01-01 01:00:00,0.3
2024-01-01 02:00:00,0.2
...
```

### Pricing Data CSV Format
```csv
datetime,price_per_kwh
2024-01-01 00:00:00,0.152
2024-01-01 01:00:00,0.134
2024-01-01 02:00:00,0.128
...
```

## Understanding the Results

The tool provides:

1. **Total Cost Comparison**: Fixed vs variable pricing total costs
2. **Monthly Breakdown**: See which months benefit most from variable pricing
3. **Cumulative Savings**: Track savings accumulation over time
4. **Price Distribution**: Understand price volatility
5. **Usage Patterns**: Identify when you use most energy vs price peaks
6. **Load Shifting Potential**: Estimate additional savings from shifting flexible loads

## Recommendation Logic

The tool recommends switching to variable pricing if:
- Total annual cost with variable pricing < fixed rate cost
- Consistent monthly savings pattern
- Your usage pattern doesn't align with peak pricing hours

## Tips for Maximum Savings with Variable Pricing

1. **Shift flexible loads** to low-price hours (night/early morning)
2. **Use smart appliances** with delayed start features
3. **Charge EVs** during off-peak hours
4. **Run high-consumption appliances** (dishwasher, washing machine) at night
5. **Monitor day-ahead prices** to plan energy-intensive activities

## Customization

You can modify the script to:
- Add network/distribution costs
- Include taxes and fees
- Account for different tariff structures
- Add solar production offset
- Include battery storage optimization

## Support

For Home Assistant DSMR integration issues, refer to:
https://www.home-assistant.io/integrations/dsmr/

For variable pricing data sources:
- Netherlands: ENTSO-E, APX
- Belgium: Belpex
- Germany: EPEX Spot
- UK: N2EX