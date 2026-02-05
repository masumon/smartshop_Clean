// Dashboard JavaScript
async function loadDashboard() {
    try {
        const response = await fetch('/dashboard/stats');
        const data = await response.json();
        
        document.getElementById('todaySales').textContent = data.total_sales || 0;
        document.getElementById('totalRevenue').textContent = '৳ ' + (data.total_revenue || 0);
    } catch (error) {
        console.error('Failed to load dashboard:', error);
    }
}

loadDashboard();
