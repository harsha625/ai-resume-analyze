const themeToggle = document.getElementById('theme-toggle');
const copyLink = document.getElementById('copy-link');
const toast = document.getElementById('toast');

const userPrefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
const savedTheme = localStorage.getItem('resumeAnalyzerTheme');

const theme = savedTheme || (userPrefersDark ? 'dark' : 'light');
document.documentElement.setAttribute('data-theme', theme);
if (themeToggle) {
    themeToggle.textContent = theme === 'dark' ? 'Light mode' : 'Dark mode';
    themeToggle.title = 'Toggle dark/light mode (Ctrl+M)';
}

function toggleTheme() {
    const current = document.documentElement.getAttribute('data-theme');
    const nextTheme = current === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', nextTheme);
    localStorage.setItem('resumeAnalyzerTheme', nextTheme);
    if (themeToggle) {
        themeToggle.textContent = nextTheme === 'dark' ? 'Light mode' : 'Dark mode';
    }
}

function showToast(message) {
    if (!toast) return;
    toast.textContent = message;
    toast.classList.add('show');
    setTimeout(() => toast.classList.remove('show'), 2200);
}

if (themeToggle) {
    themeToggle.addEventListener('click', toggleTheme);
}

window.addEventListener('keydown', (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'm') {
        event.preventDefault();
        toggleTheme();
        showToast(`Switched to ${document.documentElement.getAttribute('data-theme')} mode`);
    }
});

if (copyLink) {
    copyLink.addEventListener('click', async () => {
        const pageUrl = window.location.href;
        try {
            await navigator.clipboard.writeText(pageUrl);
            showToast('Link copied to clipboard!');
        } catch {
            showToast('Unable to copy link.');
        }
    });
}
