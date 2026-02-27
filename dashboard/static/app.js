/**
 * Dental AI Dashboard — Client-side JavaScript
 */

/**
 * Complete a callback request and refresh the page.
 * @param {string} callbackId - The callback request ID.
 */
async function completeCallback(callbackId) {
    if (!confirm('Mark this callback as completed?')) return;

    try {
        const response = await fetch(`/api/callbacks/${callbackId}/complete`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
        });
        const data = await response.json();
        if (data.success) {
            location.reload();
        } else {
            alert('Failed to update callback status.');
        }
    } catch (err) {
        console.error('Error completing callback:', err);
        alert('Network error. Please try again.');
    }
}

/**
 * Acknowledge an emergency escalation and refresh the page.
 * @param {string} escalationId - The escalation ID.
 */
async function acknowledgeEmergency(escalationId) {
    if (!confirm('Acknowledge this emergency? The patient expects a callback.')) return;

    try {
        const response = await fetch(`/api/emergencies/${escalationId}/acknowledge`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
        });
        const data = await response.json();
        if (data.success) {
            location.reload();
        } else {
            alert('Failed to acknowledge emergency.');
        }
    } catch (err) {
        console.error('Error acknowledging emergency:', err);
        alert('Network error. Please try again.');
    }
}

// Auto-refresh the overview page every 30 seconds
if (window.location.pathname === '/') {
    setInterval(() => {
        location.reload();
    }, 30000);
}
