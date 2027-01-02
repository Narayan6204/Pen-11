/**
 * github-release.js
 * GitHub REST API v3 Latest Release Fetcher with 4-Tier Fallback Cache.
 * Retrieves version tags, download asset links, changelogs, and file sizes for Pen 11.
 */

const REPO_OWNER = 'Narayan6204';
const REPO_NAME = 'Pen-11';
const API_URL = `https://api.github.com/repos/${REPO_OWNER}/${REPO_NAME}/releases/latest`;
const CACHE_KEY = 'pen11_github_release_cache_v5';
const CACHE_TTL_MS = 10 * 60 * 1000; // 10 minutes

// Tier 4: Hardcoded Resilience Fallback (Guarantees UI never breaks offline or during rate-limits)
const STATIC_FALLBACK = {
  tagName: 'v2.4.0',
  version: '2.4.0',
  name: 'Pen 11 v2.4.0',
  publishedAt: '2027-01-02T14:19:36Z',
  downloadUrl: `https://github.com/${REPO_OWNER}/${REPO_NAME}/releases/latest`,
  directDownloadUrl: `https://github.com/${REPO_OWNER}/${REPO_NAME}/releases/download/v2.4.0/Pen.11.exe`,
  zipDownloadUrl: `https://github.com/${REPO_OWNER}/${REPO_NAME}/releases/download/v2.4.0/Pen-11-v2.4.0-Windows.zip`,
  installerDownloadUrl: `https://github.com/${REPO_OWNER}/${REPO_NAME}/releases/download/v2.4.0/Pen-11-Setup-2.4.0.0.exe`,
  assetName: 'Pen.11.exe',
  assetSize: 26510357,
  sizeFormatted: '25.3 MB',
  zipSizeFormatted: '25.0 MB',
  installerSizeFormatted: '27.0 MB',
  body: 'Pen 11 v2.4.0 adds automatic tablet setup, customizable stylus side buttons, F13–F24 tablet keys, and an optional per-user Windows installer. It also improves drawing, selection, Undo/Redo, display-scaling recovery, and duplicate-launch handling.',
  source: 'static_fallback'
};

// Optional mirror configuration. Empty fileId keeps downloads on GitHub.
export const GDRIVE_CONFIG = {
  fileId: '',
  mirrorUrl: 'https://github.com/Narayan6204/Pen-11/releases/latest'
};

/**
 * Formats bytes to human-readable size string
 * @param {number} bytes 
 * @returns {string}
 */
export function formatBytes(bytes) {
  if (!bytes || isNaN(bytes)) return '25.3 MB';
  const units = ['B', 'KB', 'MB', 'GB'];
  let i = 0;
  let size = bytes;
  while (size >= 1024 && i < units.length - 1) {
    size /= 1024;
    i++;
  }
  return `${size.toFixed(1)} ${units[i]}`;
}

export class GitHubReleaseManager {
  constructor() {
    this.cachedData = null;
  }

  /**
   * Fetches the latest release using the 4-tier fallback system
   * @returns {Promise<Object>}
   */
  async getLatestRelease() {
    // 1. Tier 2: Check localStorage cache
    const localCached = this._readCache(localStorage);
    if (localCached && Date.now() - localCached.timestamp < CACHE_TTL_MS) {
      this.cachedData = { ...localCached.data, source: 'localStorage' };
      return this.cachedData;
    }

    // 2. Tier 1: Try Fresh Network Fetch from GitHub REST API
    try {
      const response = await fetch(API_URL, {
        headers: {
          'Accept': 'application/vnd.github.v3+json'
        }
      });

      if (response.ok) {
        const json = await response.json();
        const parsed = this._parseReleaseJson(json);
        this._writeCache(localStorage, parsed);
        this._writeCache(sessionStorage, parsed);
        this.cachedData = { ...parsed, source: 'network' };
        return this.cachedData;
      }
    } catch (err) {
      console.warn('[GitHubReleaseManager] Network fetch failed, falling back to cache tiers:', err);
    }

    // 3. Tier 3: Check sessionStorage or stale localStorage
    const sessionCached = this._readCache(sessionStorage);
    if (sessionCached) {
      this.cachedData = { ...sessionCached.data, source: 'sessionStorage' };
      return this.cachedData;
    }

    if (localCached) {
      this.cachedData = { ...localCached.data, source: 'stale_localStorage' };
      return this.cachedData;
    }

    // 4. Tier 4: Static Fallback
    this.cachedData = STATIC_FALLBACK;
    return this.cachedData;
  }

  _parseReleaseJson(json) {
    const assets = json.assets || [];
    const exeAsset =
      assets.find(a => /^Pen\.11\.exe$/i.test(a.name))
      || assets.find(a => /^Pen11-x64\.exe$/i.test(a.name))
      || assets.find(a => /\.exe$/i.test(a.name) && !/^Pen-11-Setup-/i.test(a.name))
      || assets[0];
    const zipAsset = assets.find(a => a.name.endsWith('.zip'));
    const installerAsset = assets.find(a => /^Pen-11-Setup-.*\.exe$/i.test(a.name));

    return {
      tagName: json.tag_name || 'v2.4.0',
      version: (json.tag_name || 'v2.4.0').replace(/^v/, ''),
      name: json.name || 'Pen 11 Release',
      publishedAt: json.published_at,
      downloadUrl: json.html_url || STATIC_FALLBACK.downloadUrl,
      directDownloadUrl: exeAsset ? exeAsset.browser_download_url : STATIC_FALLBACK.directDownloadUrl,
      zipDownloadUrl: zipAsset ? zipAsset.browser_download_url : STATIC_FALLBACK.zipDownloadUrl,
      installerDownloadUrl: installerAsset ? installerAsset.browser_download_url : (json.html_url || STATIC_FALLBACK.downloadUrl),
      assetName: exeAsset ? exeAsset.name : STATIC_FALLBACK.assetName,
      assetSize: exeAsset ? exeAsset.size : STATIC_FALLBACK.assetSize,
      sizeFormatted: exeAsset ? formatBytes(exeAsset.size) : STATIC_FALLBACK.sizeFormatted,
      zipSizeFormatted: zipAsset ? formatBytes(zipAsset.size) : STATIC_FALLBACK.zipSizeFormatted,
      installerSizeFormatted: installerAsset ? formatBytes(installerAsset.size) : STATIC_FALLBACK.installerSizeFormatted,
      body: json.body || STATIC_FALLBACK.body
    };
  }

  _readCache(storage) {
    try {
      const raw = storage.getItem(CACHE_KEY);
      if (raw) return JSON.parse(raw);
    } catch (e) {
      // Storage blocked or invalid
    }
    return null;
  }

  _writeCache(storage, data) {
    try {
      storage.setItem(CACHE_KEY, JSON.stringify({
        timestamp: Date.now(),
        data
      }));
    } catch (e) {
      // Storage quota exceeded or disabled
    }
  }

  /**
   * Automatically updates all download links and version badges in the DOM
   */
  async updateDOM() {
    const release = await this.getLatestRelease();

    // Update Version Badges & Text
    document.querySelectorAll('[data-gh-version]').forEach(el => {
      el.textContent = release.tagName;
    });

    // Update .EXE Download Links
    document.querySelectorAll('[data-gh-download-url]').forEach(el => {
      el.setAttribute('href', release.directDownloadUrl || release.downloadUrl);
    });

    // Update .ZIP Download Links
    document.querySelectorAll('[data-gh-zip-url]').forEach(el => {
      el.setAttribute('href', release.zipDownloadUrl || release.downloadUrl);
    });

    document.querySelectorAll('[data-gh-installer-url]').forEach(el => {
      el.setAttribute('href', release.installerDownloadUrl || release.downloadUrl);
    });

    // Update the optional mirror link only when a mirror is configured.
    document.querySelectorAll('[data-gdrive-download-url]').forEach(el => {
      if (GDRIVE_CONFIG.fileId) {
        el.setAttribute('href', `https://drive.usercontent.google.com/download?id=${GDRIVE_CONFIG.fileId}&export=download`);
      } else if (GDRIVE_CONFIG.mirrorUrl) {
        el.setAttribute('href', GDRIVE_CONFIG.mirrorUrl);
      }
    });

    // Update File Size Badges
    document.querySelectorAll('[data-gh-size]').forEach(el => {
      el.textContent = release.sizeFormatted;
    });

    // Update ZIP File Size Badges
    document.querySelectorAll('[data-gh-zip-size]').forEach(el => {
      el.textContent = release.zipSizeFormatted;
    });

    document.querySelectorAll('[data-gh-installer-size]').forEach(el => {
      el.textContent = release.installerSizeFormatted;
    });

    // Update Release Notes / Date
    document.querySelectorAll('[data-gh-date]').forEach(el => {
      if (release.publishedAt) {
        const date = new Date(release.publishedAt);
        el.textContent = date.toLocaleDateString(undefined, {
          year: 'numeric',
          month: 'short',
          day: 'numeric'
        });
      }
    });

    return release;
  }
}

export const gitHubReleaseManager = new GitHubReleaseManager();
