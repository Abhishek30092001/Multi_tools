// Tab switching for login/signup
document.addEventListener('DOMContentLoaded', function() {
    const loginTab = document.getElementById('login-tab');
    const signupTab = document.getElementById('signup-tab');
    const loginForm = document.getElementById('login-form');
    const signupForm = document.getElementById('signup-form');

    if (loginTab && signupTab && loginForm && signupForm) {
        loginTab.addEventListener('click', function() {
            loginTab.classList.add('text-blue-600', 'border-blue-600');
            loginTab.classList.remove('text-gray-500', 'border-transparent');
            signupTab.classList.remove('text-blue-600', 'border-blue-600');
            signupTab.classList.add('text-gray-500', 'border-transparent');
            loginForm.classList.remove('hidden');
            signupForm.classList.add('hidden');
        });

        signupTab.addEventListener('click', function() {
            signupTab.classList.add('text-blue-600', 'border-blue-600');
            signupTab.classList.remove('text-gray-500', 'border-transparent');
            loginTab.classList.remove('text-blue-600', 'border-blue-600');
            loginTab.classList.add('text-gray-500', 'border-transparent');
            signupForm.classList.remove('hidden');
            loginForm.classList.add('hidden');
        });
    }

    // Tool card click handlers
    const toolCards = document.querySelectorAll('.group');
    toolCards.forEach(card => {
        card.addEventListener('click', function() {
            const toolUrl = this.getAttribute('data-url');
            if (toolUrl) {
                window.location.href = toolUrl;
            }
        });
    });

    // Navigation button handlers
    const sqlConsoleBtn = document.getElementById('sqlConsoleBtn');
    const dataImportBtn = document.getElementById('dataImportBtn');
    const sqlConsolePage = document.getElementById('sqlConsolePage');
    const dataImportPage = document.getElementById('dataImportPage');

    if (sqlConsoleBtn && dataImportBtn && sqlConsolePage && dataImportPage) {
        sqlConsoleBtn.addEventListener('click', function() {
            showPage('sqlConsolePage');
            updateNavButtons(this);
        });
        
        dataImportBtn.addEventListener('click', function() {
            showPage('dataImportPage');
            updateNavButtons(this);
        });
    }

    // Add scroll animations
    const observerOptions = {
        threshold: 0.1,
        rootMargin: '0px 0px -50px 0px'
    };

    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.style.opacity = '1';
                entry.target.style.transform = 'translateY(0)';
            }
        });
    }, observerOptions);

    // Observe tool cards for animation
    document.querySelectorAll('.group').forEach(card => {
        card.style.opacity = '0';
        card.style.transform = 'translateY(20px)';
        card.style.transition = 'opacity 0.6s ease, transform 0.6s ease';
        observer.observe(card);
    });
});

// Page navigation functions
function showPage(pageId) {
    // Hide all pages
    document.querySelectorAll('.page-container').forEach(page => {
        page.classList.remove('page-active');
    });
    
    // Show the selected page
    const targetPage = document.getElementById(pageId);
    if (targetPage) {
        targetPage.classList.add('page-active');
    }
}

function updateNavButtons(activeButton) {
    // Reset all nav buttons
    document.querySelectorAll('nav button').forEach(button => {
        button.classList.remove('nav-active');
        if (button.id === 'sqlConsoleBtn') {
            button.classList.add('bg-blue-500', 'hover:bg-blue-600');
            button.classList.remove('nav-active');
        } else if (button.id === 'dataImportBtn') {
            button.classList.add('bg-green-500', 'hover:bg-green-600');
            button.classList.remove('nav-active');
        }
    });
    
    // Set active button
    activeButton.classList.add('nav-active');
    activeButton.classList.remove('bg-blue-500', 'bg-green-500', 'hover:bg-blue-600', 'hover:bg-green-600');
}

// Show login alert for non-authenticated users
function showLoginAlert() {
    const alertDiv = document.createElement('div');
    alertDiv.className = 'fixed top-4 right-4 bg-blue-600 text-white px-6 py-4 rounded-xl shadow-lg z-50 transform animate-slide-in';
    alertDiv.innerHTML = `
        <div class="flex items-center">
            <i class="fas fa-info-circle mr-3"></i>
            <span>Please login or sign up to use this tool!</span>
        </div>
    `;
    document.body.appendChild(alertDiv);
    
    setTimeout(() => {
        alertDiv.remove();
        window.location.href = '/login-signup';
    }, 2000);
}

// Add custom animation
const style = document.createElement('style');
style.textContent = `
    @keyframes slide-in {
        from {
            transform: translateX(100%);
            opacity: 0;
        }
        to {
            transform: translateX(0);
            opacity: 1;
        }
    }
    .animate-slide-in {
        animation: slide-in 0.3s ease-out;
    }
`;
document.head.appendChild(style);

// Database Tool Specific Functions
function handleKeyDown(event) {
    // Ctrl+Enter to execute query
    if (event.ctrlKey && event.key === 'Enter') {
        event.preventDefault();
        executeQuery();
    }
    
    // Tab key for indentation
    if (event.key === 'Tab') {
        event.preventDefault();
        const textarea = event.target;
        const start = textarea.selectionStart;
        const end = textarea.selectionEnd;
        
        textarea.value = textarea.value.substring(0, start) + '    ' + textarea.value.substring(end);
        textarea.selectionStart = textarea.selectionEnd = start + 4;
    }
}

// Insert table name with proper quoting
function insertTableName(tableName) {
    const dbName = document.getElementById('dbSelect')?.value;
    let quotedName = tableName;
    
    if (dbName) {
        // Determine proper quoting based on database type
        if (dbName.toLowerCase().includes('mysql') || dbName.toLowerCase().includes('mariadb')) {
            quotedName = `\`${tableName}\``;
        } else {
            quotedName = `"${tableName}"`;
        }
    }
    
    const queryTextarea = document.getElementById('query');
    if (queryTextarea) {
        const cursorPos = queryTextarea.selectionStart;
        const textBefore = queryTextarea.value.substring(0, cursorPos);
        const textAfter = queryTextarea.value.substring(cursorPos);
        
        queryTextarea.value = textBefore + quotedName + textAfter;
        queryTextarea.focus();
        queryTextarea.setSelectionRange(cursorPos + quotedName.length, cursorPos + quotedName.length);
        
        showNotification(`Inserted table: ${quotedName}`, 'success');
    }
}

// Show notification function
function showNotification(message, type = 'info') {
    const existingNotifications = document.querySelectorAll('.custom-notification');
    existingNotifications.forEach(notification => notification.remove());
    
    const colors = {
        success: 'bg-green-500',
        error: 'bg-red-500',
        warning: 'bg-yellow-500',
        info: 'bg-blue-500'
    };
    
    const icons = {
        success: 'fa-check-circle',
        error: 'fa-exclamation-circle',
        warning: 'fa-exclamation-triangle',
        info: 'fa-info-circle'
    };
    
    const notification = document.createElement('div');
    notification.className = `custom-notification fixed top-4 right-4 ${colors[type]} text-white p-4 rounded-lg shadow-lg z-50 transform transition-transform duration-300 translate-x-full`;
    notification.innerHTML = `
        <div class="flex items-center">
            <i class="fas ${icons[type]} mr-3"></i>
            <span>${message}</span>
        </div>
    `;
    
    document.body.appendChild(notification);
    
    setTimeout(() => {
        notification.classList.remove('translate-x-full');
    }, 10);
    
    setTimeout(() => {
        notification.classList.add('translate-x-full');
        setTimeout(() => {
            if (notification.parentNode) {
                notification.parentNode.removeChild(notification);
            }
        }, 300);
    }, 5000);
}

// Initialize database tool when page loads
function initDatabaseTool() {
    console.log('Database tool initialized');
    // Add any additional initialization code here
}

// Call initialization when DOM is loaded
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initDatabaseTool);
} else {
    initDatabaseTool();
}