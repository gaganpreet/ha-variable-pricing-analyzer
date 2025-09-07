# Home Assistant Variable Pricing Analyzer

This tool helps you determine whether switching from a fixed energy contract to variable pricing would be beneficial based on your historical usage patterns. Specifically designed for Netherlands users with Home Assistant DSMR integration and EnergyZero variable pricing.

## Features

- **Automatic data fetching**: Pulls usage data from Home Assistant and pricing from EnergyZero API
- **Multi-sensor support**: Handles day/night tariffs and renamed sensors automatically
- **Cost comparison**: Fixed vs variable pricing analysis with detailed breakdown
- **Load-shifting opportunities**: Identifies potential additional savings
- **Visual reports**: Comprehensive charts and analysis
- **CLI interface**: Easy to use command-line tool

## Requirements

- Python 3.9+ with uv package manager
- Home Assistant with DSMR integration
- Home Assistant Long-term Statistics enabled

## Quick Start

### 1. Fetch Your Home Assistant Usage Data

First, export your energy usage data:

```bash
uv run fetch_home_assistant_data.py
```

This will automatically discover your energy dashboard sensors and export 1 year of hourly usage data to `data/home_assistant_usage.csv`.

### 2. Run the Analysis

Analyze your usage against EnergyZero variable pricing:

```bash
uv run energy_pricing_analyzer.py --fixed-rate 0.25
```

The analyzer will automatically:
- Load your Home Assistant usage data
- Fetch EnergyZero pricing for your usage period
- Generate detailed cost comparison
- Create visual reports and recommendations

## CLI Options

```bash
uv run energy_pricing_analyzer.py [options]

Options:
  --fixed-rate RATE     Your current fixed rate in EUR/kWh (required)
  --output-dir DIR      Output directory for reports (default: ./data)
  --no-vat             Exclude VAT from EnergyZero prices (default: include VAT)
  -h, --help           Show help message
```

## Example Usage

```bash
# Basic analysis with your fixed rate
uv run energy_pricing_analyzer.py --fixed-rate 0.28

# Save reports to custom directory
uv run energy_pricing_analyzer.py --fixed-rate 0.25 --output-dir ./reports

# Exclude VAT from variable pricing
uv run energy_pricing_analyzer.py --fixed-rate 0.22 --no-vat
```

## Output Files

The analyzer creates:
- `data/analysis_report.png` - Visual report with charts
- `data/detailed_analysis.xlsx` - Excel file with detailed breakdown
- `data/energyzero_pricing.csv` - Downloaded EnergyZero pricing data
- Console output with clear recommendation

## Understanding the Results

The analysis provides:

1. **Total Cost Comparison**: Fixed vs variable pricing total costs
2. **Monthly Breakdown**: See which months benefit most from variable pricing
3. **Cumulative Savings**: Track savings accumulation over time
4. **Price Distribution**: Understand EnergyZero price volatility
5. **Usage Patterns**: Identify when you use most energy vs price peaks
6. **Load Shifting Potential**: Estimate additional savings from shifting flexible loads

## Recommendation Logic

The tool recommends switching to variable pricing if:
- Total annual cost with EnergyZero variable pricing < fixed rate cost
- Consistent monthly savings pattern
- Your usage pattern doesn't align with peak pricing hours

## Tips for Maximum Savings with Variable Pricing

1. **Monitor day-ahead prices** - EnergyZero prices are published daily
2. **Shift flexible loads** to low-price hours (typically night/early morning)
3. **Use smart appliances** with delayed start features
4. **Charge EVs** during off-peak hours
5. **Run high-consumption appliances** (dishwasher, washing machine) at night

## Home Assistant Integration Setup

Ensure your Home Assistant has:
1. **DSMR integration** configured and working
2. **Energy dashboard** configured with your electricity sensors
3. **Long-term Statistics** enabled (default)
4. **Accessible via network** for the data fetching script

## Troubleshooting

### Common Issues

**"No usage data found"**
- Run `fetch_home_assistant_data.py` first
- Check Home Assistant energy dashboard configuration
- Verify DSMR integration is working

**"EnergyZero API error"**
- Check internet connection
- Verify date ranges are not too far in the past
- EnergyZero data typically available for recent months

**"Multiple sensors detected"**
- The tool automatically handles day/night tariffs
- Sensor renaming is handled automatically
- All configured energy dashboard sensors are merged

For Home Assistant DSMR integration help:
https://www.home-assistant.io/integrations/dsmr/

## Credits

This project was developed with the assistance of [Claude](https://claude.ai/), Anthropic's AI assistant, which helped with:
- System architecture and code structure
- Home Assistant WebSocket API integration
- EnergyZero API integration with intelligent caching
- Data processing and gap detection algorithms
- CLI interface design and user experience

The code has been functionally tested but not formally reviewed for security or best practices.