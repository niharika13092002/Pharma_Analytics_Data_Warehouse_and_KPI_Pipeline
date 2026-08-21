// Global chart references so we can destroy/update them on reload
let charts = {
    trends: null,
    productTypes: null,
    manufacturers: null,
    dosageForms: null
};

// Global drug records for search filtering
let drugRecords = [];

// Initialize everything
document.addEventListener('DOMContentLoaded', () => {
    switchTab('dashboard');
    refreshAllData();
});

// Toast notification helper
function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = 'toast';
    
    let borderColors = {
        info: '#3b82f6',
        success: '#10b981',
        error: '#ef4444',
        warning: '#f59e0b'
    };
    toast.style.borderLeftColor = borderColors[type] || borderColors.info;
    
    toast.innerHTML = `
        <span><i class="fa-solid ${type === 'success' ? 'fa-circle-check' : 'fa-circle-info'}" style="margin-right: 0.5rem; color: ${borderColors[type]}"></i>${message}</span>
        <i class="fa-solid fa-xmark" style="cursor: pointer; opacity: 0.5;" onclick="this.parentElement.remove()"></i>
    `;
    
    container.appendChild(toast);
    
    // Auto-remove after 4 seconds
    setTimeout(() => {
        toast.style.opacity = '0';
        setTimeout(() => toast.remove(), 300);
    }, 4000);
}

// Tab switcher
function switchTab(tabName) {
    const tabs = ['dashboard', 'pipeline', 'explorer'];
    tabs.forEach(t => {
        const view = document.getElementById(`view-${t}`);
        if (view) {
            view.style.display = (t === tabName) ? 'block' : 'none';
        }
    });

    // Update active nav item style
    const navItems = document.querySelectorAll('.nav-item');
    navItems.forEach(item => {
        const onClickAttr = item.getAttribute('onclick');
        if (onClickAttr && onClickAttr.includes(tabName)) {
            item.classList.add('active');
        } else {
            item.classList.remove('active');
        }
    });

    // Update page title
    const titleEl = document.getElementById('page-title');
    const subtitleEl = document.getElementById('page-subtitle');
    if (tabName === 'dashboard') {
        titleEl.textContent = 'Analytics Dashboard';
        subtitleEl.textContent = 'Interactive KPI reporting and warehouse metrics';
    } else if (tabName === 'pipeline') {
        titleEl.textContent = 'Data Pipeline Manager';
        subtitleEl.textContent = 'Orchestrate scraping and ETL operations';
    } else if (tabName === 'explorer') {
        titleEl.textContent = 'Warehouse Explorer';
        subtitleEl.textContent = 'Search and explore the fully transformed data';
    }
}

// Refresh all dashboard metrics
async function refreshAllData() {
    showToast('Syncing with PostgreSQL Data Warehouse...', 'info');
    try {
        await Promise.all([
            fetchKPIs(),
            fetchTrendsChart(),
            fetchProductTypesChart(),
            fetchManufacturersChart(),
            fetchDosageFormsChart(),
            fetchRecentDrugs()
        ]);
        showToast('Data Warehouse sync complete!', 'success');
    } catch (err) {
        showToast('Failed to sync details from PostgreSQL.', 'error');
        console.error(err);
    }
}

// Fetch general KPIs
async function fetchKPIs() {
    const res = await fetch('/api/kpis');
    const data = await res.json();
    document.getElementById('kpi-drugs').textContent = data.total_drugs.toLocaleString();
    document.getElementById('kpi-manufacturers').textContent = data.total_manufacturers.toLocaleString();
    document.getElementById('kpi-labels').textContent = data.total_labels.toLocaleString();
}

// Render Monthly Trends Area Chart
async function fetchTrendsChart() {
    const res = await fetch('/api/monthly-trends');
    const data = await res.json();
    
    const categories = data.map(item => item.label_month);
    const seriesData = data.map(item => item.label_count);

    const options = {
        chart: {
            type: 'area',
            height: 350,
            toolbar: { show: false },
            background: 'transparent'
        },
        colors: ['#10b981'],
        dataLabels: { enabled: false },
        stroke: { curve: 'smooth', width: 3 },
        fill: {
            type: 'gradient',
            gradient: {
                shadeIntensity: 1,
                opacityFrom: 0.45,
                opacityTo: 0.05,
                stops: [0, 95]
            }
        },
        grid: {
            borderColor: 'rgba(255, 255, 255, 0.05)',
            yaxis: { lines: { show: true } }
        },
        xaxis: {
            categories: categories,
            labels: { style: { colors: '#94a3b8' } },
            axisBorder: { show: false },
            axisTicks: { show: false }
        },
        yaxis: {
            labels: { style: { colors: '#94a3b8' } }
        },
        theme: { mode: 'dark' },
        series: [{
            name: 'Labels Submitted',
            data: seriesData
        }]
    };

    if (charts.trends) charts.trends.destroy();
    charts.trends = new ApexCharts(document.querySelector("#chart-trends"), options);
    charts.trends.render();
}

// Render Product Types Donut Chart
async function fetchProductTypesChart() {
    const res = await fetch('/api/product-types');
    const data = await res.json();
    
    const labels = data.map(item => item.product_type);
    const series = data.map(item => item.drug_count);

    const options = {
        chart: {
            type: 'donut',
            height: 350,
            background: 'transparent'
        },
        colors: ['#3b82f6', '#10b981', '#8b5cf6', '#f59e0b'],
        stroke: { colors: ['#0f172a'], width: 2 },
        labels: labels,
        legend: {
            position: 'bottom',
            labels: { colors: '#94a3b8' }
        },
        theme: { mode: 'dark' },
        series: series
    };

    if (charts.productTypes) charts.productTypes.destroy();
    charts.productTypes = new ApexCharts(document.querySelector("#chart-product-types"), options);
    charts.productTypes.render();
}

// Render Manufacturers Bar Chart
async function fetchManufacturersChart() {
    const res = await fetch('/api/manufacturer-ranking?limit=6');
    const data = await res.json();
    
    const categories = data.map(item => item.manufacturer_name.substring(0, 20) + (item.manufacturer_name.length > 20 ? '...' : ''));
    const seriesData = data.map(item => item.drug_count);

    const options = {
        chart: {
            type: 'bar',
            height: 350,
            toolbar: { show: false },
            background: 'transparent'
        },
        plotOptions: {
            bar: {
                borderRadius: 8,
                columnWidth: '50%',
                distributed: true
            }
        },
        colors: ['#3b82f6', '#6366f1', '#8b5cf6', '#ec4899', '#f59e0b', '#10b981'],
        dataLabels: { enabled: false },
        legend: { show: false },
        grid: {
            borderColor: 'rgba(255, 255, 255, 0.05)'
        },
        xaxis: {
            categories: categories,
            labels: { 
                style: { colors: '#94a3b8' },
                rotate: -30
            },
            axisBorder: { show: false },
            axisTicks: { show: false }
        },
        yaxis: {
            labels: { style: { colors: '#94a3b8' } }
        },
        theme: { mode: 'dark' },
        series: [{
            name: 'Drugs Provided',
            data: seriesData
        }]
    };

    if (charts.manufacturers) charts.manufacturers.destroy();
    charts.manufacturers = new ApexCharts(document.querySelector("#chart-manufacturers"), options);
    charts.manufacturers.render();
}

// Render Dosage Forms Horizontal Bar Chart
async function fetchDosageFormsChart() {
    const res = await fetch('/api/dosage-forms?limit=6');
    const data = await res.json();
    
    const categories = data.map(item => item.dosage_form);
    const seriesData = data.map(item => item.drug_count);

    const options = {
        chart: {
            type: 'bar',
            height: 350,
            toolbar: { show: false },
            background: 'transparent'
        },
        plotOptions: {
            bar: {
                borderRadius: 6,
                horizontal: true,
                barHeight: '60%'
            }
        },
        colors: ['#8b5cf6'],
        dataLabels: { enabled: false },
        grid: {
            borderColor: 'rgba(255, 255, 255, 0.05)'
        },
        xaxis: {
            labels: { style: { colors: '#94a3b8' } },
            axisBorder: { show: false },
            axisTicks: { show: false }
        },
        yaxis: {
            categories: categories,
            labels: { style: { colors: '#94a3b8' } }
        },
        theme: { mode: 'dark' },
        series: [{
            name: 'Drug Count',
            data: seriesData
        }]
    };

    if (charts.dosageForms) charts.dosageForms.destroy();
    charts.dosageForms = new ApexCharts(document.querySelector("#chart-dosage-forms"), options);
    charts.dosageForms.render();
}

// Fetch all warehouse records for the explorer table
async function fetchRecentDrugs() {
    const res = await fetch('/api/recent-drugs?limit=50');
    drugRecords = await res.json();
    renderTable(drugRecords);
}

// Render the rows in the drug explorer table
function renderTable(records) {
    const tableBody = document.getElementById('table-body');
    if (!records || records.length === 0) {
        tableBody.innerHTML = `
            <tr>
                <td colspan="8" style="text-align: center; color: var(--text-secondary); padding: 3rem;">
                    No records found matching search.
                </td>
            </tr>
        `;
        return;
    }
    
    tableBody.innerHTML = records.map(rec => {
        const isRx = rec.product_type && rec.product_type.toLowerCase().includes('prescription');
        const badgeClass = isRx ? 'badge-rx' : (rec.product_type ? 'badge-otc' : 'badge-generic');
        const productTypeLabel = isRx ? 'Rx' : (rec.product_type ? 'OTC' : 'Other');
        
        return `
            <tr>
                <td style="font-weight: 600; color: #fff;">${rec.drug_name}</td>
                <td>${rec.active_ingredient}</td>
                <td>${rec.dosage_form || '<span style="opacity: 0.3">N/A</span>'}</td>
                <td>${rec.route || '<span style="opacity: 0.3">N/A</span>'}</td>
                <td><span class="badge ${badgeClass}">${productTypeLabel}</span></td>
                <td>${rec.manufacturer}</td>
                <td><span style="font-size: 0.85rem; color: var(--text-secondary);">${rec.marketing_status || 'Unknown'}</span></td>
                <td style="font-family: monospace;">${rec.label_date}</td>
            </tr>
        `;
    }).join('');
}

// Client-side search filtering
function filterTable() {
    const query = document.getElementById('search-box').value.toLowerCase().trim();
    if (!query) {
        renderTable(drugRecords);
        return;
    }

    const filtered = drugRecords.filter(rec => {
        return (
            (rec.drug_name && rec.drug_name.toLowerCase().includes(query)) ||
            (rec.active_ingredient && rec.active_ingredient.toLowerCase().includes(query)) ||
            (rec.dosage_form && rec.dosage_form.toLowerCase().includes(query)) ||
            (rec.manufacturer && rec.manufacturer.toLowerCase().includes(query)) ||
            (rec.route && rec.route.toLowerCase().includes(query)) ||
            (rec.product_type && rec.product_type.toLowerCase().includes(query))
        );
    });

    renderTable(filtered);
}

// Trigger DailyMed python scraper script in background
async function triggerScraper() {
    showToast('Starting DailyMed scraper process...', 'info');
    const consoleEl = document.getElementById('console-output');
    consoleEl.textContent = '[SYSTEM] Launching DailyMed Scraper...\n';
    
    try {
        const res = await fetch('/api/run-scraper', { method: 'POST' });
        const data = await res.json();
        
        consoleEl.textContent += `[STATUS] ${data.status}\n`;
        consoleEl.textContent += `[OUTPUT]\n${data.output}\n`;
        
        if (data.success) {
            showToast('Scraping session finished successfully!', 'success');
        } else {
            showToast('Scraper run encountered an error.', 'error');
        }
    } catch (err) {
        showToast('Error connecting to backend scraper control.', 'error');
        consoleEl.textContent += `[ERROR] Connection failed: ${err.message}\n`;
    }
}

// Trigger ETL pipeline script in background
async function triggerETL() {
    showToast('Starting PostgreSQL ETL execution...', 'info');
    const consoleEl = document.getElementById('console-output');
    consoleEl.textContent = '[SYSTEM] Initializing ETL load...\n';
    
    try {
        const res = await fetch('/api/run-etl', { method: 'POST' });
        const data = await res.json();
        
        consoleEl.textContent += `[STATUS] ${data.status}\n`;
        consoleEl.textContent += `[OUTPUT]\n${data.output}\n`;
        
        if (data.success) {
            showToast('ETL loaded and indexed successfully!', 'success');
            // Refresh dashboard data as database state has changed
            refreshAllData();
        } else {
            showToast('ETL pipeline run encountered an error.', 'error');
        }
    } catch (err) {
        showToast('Error connecting to backend ETL control.', 'error');
        consoleEl.textContent += `[ERROR] Connection failed: ${err.message}\n`;
    }
}
