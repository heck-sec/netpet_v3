/**
 * HeckSec v3.8 - Notification Manager
 */

export class NotificationManager {
  static show(message, type = 'info', onClick = null) {
    // Create notification element
    const notification = document.createElement('div');
    notification.className = `notification notification-${type}`;
    notification.innerHTML = `
      <div class="notification-content">
        <span class="notification-message">${message}</span>
        <button class="notification-close">&times;</button>
      </div>
    `;

    // Add styles if not already added
    if (!document.getElementById('notification-styles')) {
      const styles = document.createElement('style');
      styles.id = 'notification-styles';
      styles.textContent = `
        .notification {
          position: fixed;
          top: 20px;
          right: 20px;
          background: var(--bg-secondary);
          border: 1px solid var(--border-color);
          border-radius: 4px;
          padding: 1rem;
          max-width: 400px;
          z-index: 1000;
          animation: slideIn 0.3s ease-out;
        }
        .notification-info { border-color: var(--accent-secondary); }
        .notification-success { border-color: var(--accent-primary); }
        .notification-warning { border-color: #ffa500; }
        .notification-error { border-color: var(--accent-danger); }
        .notification-content {
          display: flex;
          justify-content: space-between;
          align-items: center;
          gap: 1rem;
        }
        .notification-message {
          color: var(--text-primary);
          font-family: 'Courier New', monospace;
        }
        .notification-close {
          background: none;
          border: none;
          color: var(--text-secondary);
          cursor: pointer;
          font-size: 1.2rem;
        }
        @keyframes slideIn {
          from { transform: translateX(100%); opacity: 0; }
          to { transform: translateX(0); opacity: 1; }
        }
      `;
      document.head.appendChild(styles);
    }

    // Add click handler
    if (onClick) {
      notification.style.cursor = 'pointer';
      notification.addEventListener('click', onClick);
    }

    // Add close handler
    const closeBtn = notification.querySelector('.notification-close');
    closeBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      notification.remove();
    });

    // Add to page
    document.body.appendChild(notification);

    // Auto-remove after 5 seconds
    setTimeout(() => {
      if (notification.parentNode) {
        notification.remove();
      }
    }, 5000);

    return notification;
  }
}