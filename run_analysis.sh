#!/bin/bash

echo "Home Assistant Variable Pricing Analyzer"
echo "========================================"
echo ""
echo "Select an option:"
echo "1. Run demo analysis with sample data"
echo "2. Fetch data from Home Assistant"
echo "3. Fetch variable pricing data"
echo "4. Run analysis with your data"
echo ""
read -p "Enter choice (1-4): " choice

case $choice in
    1)
        echo "Running demo analysis..."
        uv run energy_pricing_analyzer.py
        ;;
    2)
        echo "Fetching Home Assistant data..."
        uv run fetch_home_assistant_data.py
        ;;
    3)
        echo "Fetching variable pricing data..."
        uv run fetch_variable_pricing.py
        ;;
    4)
        echo "Running analysis with your data..."
        echo "Make sure you have:"
        echo "  - data/usage_data.csv (from Home Assistant)"
        echo "  - data/variable_pricing.csv (from pricing source)"
        read -p "Press Enter to continue..."
        uv run energy_pricing_analyzer.py
        ;;
    *)
        echo "Invalid choice"
        exit 1
        ;;
esac