// Dashboard JavaScript
async function loadDashboard() {
    try {
        const response = await fetch('/api/dashboard');

        if (!response.ok) {
            throw new Error(`API error: ${response.status}`);
        }

        const data = await response.json();

        // Update all dashboard elements
        updateElement('todaySales', data.todaySales);
        updateElement('totalRevenue', data.totalRevenue);
        updateElement('totalCustomers', `${data.totalCustomers} জন`);
        updateElement('activeProducts', `${data.activeProducts} টি`);

        console.log('✅ Dashboard loaded successfully');
    } catch (error) {
        console.error('❌ Failed to load dashboard:', error);
        setErrorState();
    }
}

function updateElement(elementId, value) {
    const element = document.getElementById(elementId);
    if (element) {
        element.textContent = value || 'N/A';
        element.classList.remove('loading');
    }
}

function setErrorState() {
    updateElement('todaySales', '⚠️ Load Error');
    updateElement('totalRevenue', '⚠️ Load Error');
    updateElement('totalCustomers', '⚠️ Load Error');
    updateElement('activeProducts', '⚠️ Load Error');
}

// Load dashboard when page is ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', loadDashboard);
} else {
    loadDashboard();
}
