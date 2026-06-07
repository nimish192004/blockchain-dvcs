const AUTO_REFRESH_MS = 5000;

const state = {
  wallet: loadWallet(),
  summary: null,
  commits: [],
  branches: [],
  activeTab: "workspace",
  activeRepoView: "code",
  selectedExplorerBranch: "main",
  selectedFilePath: null,
  refreshTimer: null,
  refreshInFlight: false,
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Request failed");
  }
  return data;
}

function loadWallet() {
  const raw = localStorage.getItem("dvcs-wallet");
  if (!raw) {
    return null;
  }
  try {
    const wallet = JSON.parse(raw);
    return wallet?.auth_provider === "metamask" ? wallet : null;
  } catch {
    return null;
  }
}

function saveWallet(wallet) {
  state.wallet = wallet;
  localStorage.setItem("dvcs-wallet", JSON.stringify(wallet));
  renderWallet();
}

function parseContentInput() {
  const raw = document.getElementById("commitContentInput").value.trim();
  if (!raw) {
    return { files: {} };
  }
  try {
    return JSON.parse(raw);
  } catch {
    return { text: raw };
  }
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function shortId(value, length = 12) {
  return value ? String(value).slice(0, length) : "none";
}

function renderWallet(message = "") {
  const walletInfo = document.getElementById("walletInfo");
  if (!state.wallet) {
    walletInfo.textContent = message || "No wallet connected. Use MetaMask to continue.";
    return;
  }
  walletInfo.textContent =
    `${message ? `${message}\n` : ""}` +
    `Address: ${state.wallet.wallet_address}\n` +
    `Provider: ${state.wallet.auth_provider || "metamask"}\n` +
    `Wallet Ready: yes`;
}

function renderNodeSummary(summary) {
  const el = document.getElementById("nodeSummary");
  const urls = (summary.node.access_urls || []).map((url) => `<div>${escapeHtml(url)}</div>`).join("");
  el.innerHTML = `
    <strong>${escapeHtml(summary.node.base_url)}</strong><br />
    <div>Share URLs:</div>
    ${urls}
    Branches: ${summary.repository.branch_count}<br />
    Users: ${summary.repository.user_count}<br />
    Commits: ${summary.repository.commit_count}<br />
    Pending Proposals: ${summary.repository.pending_commit_count}<br />
    Active Peers: ${summary.node.active_peer_count}
  `;
}

function renderPeers(peers) {
  document.getElementById("peerList").textContent =
    peers.length > 0 ? peers.join("\n") : "No peers configured.";
}

function renderBranchSelect(branches) {
  const select = document.getElementById("explorerBranchSelect");
  const options = branches.map((branch) => {
    const selected = branch.name === state.selectedExplorerBranch ? "selected" : "";
    return `<option value="${escapeHtml(branch.name)}" ${selected}>${escapeHtml(branch.name)}</option>`;
  });
  select.innerHTML = options.join("");
  if (!branches.find((branch) => branch.name === state.selectedExplorerBranch) && branches[0]) {
    state.selectedExplorerBranch = branches[0].name;
    select.value = state.selectedExplorerBranch;
  }
}

function getApprovedHeadCommit(branchName) {
  const branch = state.branches.find((item) => item.name === branchName);
  if (!branch?.head_commit_id) {
    return null;
  }
  return state.commits.find((commit) => commit.id === branch.head_commit_id) || null;
}

function getFilesForCommit(commit) {
  const files = commit?.content?.files;
  if (files && typeof files === "object") {
    return files;
  }
  if (commit?.content?.text) {
    return { "content.txt": commit.content.text };
  }
  return {};
}

function renderExplorer() {
  const tree = document.getElementById("fileTree");
  const meta = document.getElementById("fileMeta");
  const content = document.getElementById("fileContent");
  const commit = getApprovedHeadCommit(state.selectedExplorerBranch);

  if (!commit) {
    tree.innerHTML = `<div class="file-list-empty">No approved commit on this branch yet.</div>`;
    meta.textContent = "No approved branch head is available.";
    content.textContent = "";
    return;
  }

  const files = getFilesForCommit(commit);
  const paths = Object.keys(files).sort();

  if (paths.length === 0) {
    tree.innerHTML = `<div class="file-list-empty">This commit has no file map.</div>`;
    meta.textContent = `${state.selectedExplorerBranch} @ ${shortId(commit.id)} | ${commit.worktree_path || "no worktree path"}`;
    content.textContent = JSON.stringify(commit.content, null, 2);
    return;
  }

  if (!state.selectedFilePath || !files[state.selectedFilePath]) {
    state.selectedFilePath = paths[0];
  }

  tree.innerHTML = paths
    .map((path) => {
      const active = path === state.selectedFilePath ? "is-active" : "";
      return `<button class="file-tree-item ${active}" data-file-path="${escapeHtml(path)}">${escapeHtml(path)}</button>`;
    })
    .join("");

  meta.textContent =
    `${state.selectedExplorerBranch} @ ${shortId(commit.id)} | ${state.selectedFilePath} | ${commit.worktree_path || "no worktree"}`;
  content.textContent = String(files[state.selectedFilePath] ?? "");
}

function renderCommitList() {
  const commitList = document.getElementById("commitList");
  const branchCommits = state.commits.filter((commit) => commit.branch === state.selectedExplorerBranch);

  if (branchCommits.length === 0) {
    commitList.innerHTML = `<div class="status-box">No commits found for ${state.selectedExplorerBranch}.</div>`;
    return;
  }

  commitList.innerHTML = branchCommits
    .map(
      (commit) => `
        <article class="stack-card">
          <div class="stack-card-header">
            <div>
              <h3>${escapeHtml(commit.message)}</h3>
              <div class="commit-meta">
                ${escapeHtml(commit.author)} committed on ${escapeHtml(new Date(commit.timestamp).toLocaleString())}
              </div>
            </div>
            <span class="commit-status status-${escapeHtml(commit.status)}">${escapeHtml(commit.status)}</span>
          </div>
          <div class="meta-grid">
            <div class="meta-item">
              <span class="meta-label">Commit</span>
              <span class="mono">${escapeHtml(commit.id)}</span>
            </div>
            <div class="meta-item">
              <span class="meta-label">Parent</span>
              <span class="mono">${escapeHtml(commit.parent_ids?.[0] || "root")}</span>
            </div>
            <div class="meta-item">
              <span class="meta-label">Object Id</span>
              <span class="mono">${escapeHtml(commit.file_hash)}</span>
            </div>
            <div class="meta-item">
              <span class="meta-label">IPFS CID</span>
              <span class="mono">${escapeHtml(commit.content_metadata?.cid || "not pinned yet")}</span>
            </div>
          </div>
        </article>
      `,
    )
    .join("");
}

function renderBranchList() {
  const branchList = document.getElementById("branchList");
  if (state.branches.length === 0) {
    branchList.innerHTML = `<div class="status-box">No branches available.</div>`;
    return;
  }

  branchList.innerHTML = state.branches
    .map(
      (branch) => `
        <article class="stack-card">
          <div class="stack-card-header">
            <div>
              <h3>${escapeHtml(branch.name)}</h3>
              <div class="commit-meta">${escapeHtml(branch.description || "No description")}</div>
            </div>
            <span class="commit-status ${branch.name === state.selectedExplorerBranch ? "status-approved" : "status-pending"}">
              ${branch.name === state.selectedExplorerBranch ? "selected" : "branch"}
            </span>
          </div>
          <div class="meta-grid">
            <div class="meta-item">
              <span class="meta-label">Head Commit</span>
              <span class="mono">${escapeHtml(branch.head_commit_id || "none")}</span>
            </div>
            <div class="meta-item">
              <span class="meta-label">Commit Count</span>
              <span>${branch.commit_count ?? 0}</span>
            </div>
            <div class="meta-item">
              <span class="meta-label">Pending Proposals</span>
              <span>${branch.pending_count ?? 0}</span>
            </div>
            <div class="meta-item">
              <span class="meta-label">Consensus</span>
              <span>${escapeHtml(branch.consensus_type)}</span>
            </div>
          </div>
        </article>
      `,
    )
    .join("");
}

function renderGovernancePanel() {
  const el = document.getElementById("governancePanel");
  const branch = state.branches.find((item) => item.name === state.selectedExplorerBranch);
  const summary = state.summary;

  if (!branch || !summary) {
    el.innerHTML = `<div class="status-box">Governance data is not available yet.</div>`;
    return;
  }

  const eligibleRoles = Array.isArray(branch.eligible_voters) ? branch.eligible_voters.join(", ") : "none";

  el.innerHTML = `
    <article class="stack-card">
      <div class="stack-card-header">
        <div>
          <h3>${escapeHtml(branch.name)} Governance</h3>
          <div class="commit-meta">Live governance rules for the selected branch.</div>
        </div>
        <span class="countdown">${summary.node.active_peer_count} active peer(s)</span>
      </div>
      <div class="meta-grid">
        <div class="meta-item">
          <span class="meta-label">Consensus Type</span>
          <span>${escapeHtml(branch.consensus_type)}</span>
        </div>
        <div class="meta-item">
          <span class="meta-label">Vote Window</span>
          <span>${escapeHtml(String(branch.vote_window_seconds || 0))} seconds</span>
        </div>
        <div class="meta-item">
          <span class="meta-label">Required Votes</span>
          <span>${escapeHtml(String(branch.required_votes ?? "n/a"))}</span>
        </div>
        <div class="meta-item">
          <span class="meta-label">Weighted Threshold</span>
          <span>${escapeHtml(String(branch.threshold ?? "n/a"))}</span>
        </div>
        <div class="meta-item">
          <span class="meta-label">Eligible Roles</span>
          <span>${escapeHtml(eligibleRoles)}</span>
        </div>
        <div class="meta-item">
          <span class="meta-label">Pending Proposals</span>
          <span>${escapeHtml(String(summary.repository.pending_commit_count))}</span>
        </div>
      </div>
    </article>
  `;
}

function formatCountdown(deadline) {
  if (!deadline) {
    return { label: "No timer", expired: false };
  }
  const deltaMs = new Date(deadline).getTime() - Date.now();
  if (deltaMs <= 0) {
    return { label: "Voting closed", expired: true };
  }

  const totalSeconds = Math.floor(deltaMs / 1000);
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const label = `${hours}h ${minutes}m ${seconds}s left`;
  return { label, expired: false };
}

function votingCard(commit) {
  const countdown = formatCountdown(commit.voting_deadline);
  const voteButtons =
    state.wallet && commit.status === "pending" && !countdown.expired
      ? `
        <div class="vote-actions">
          <button data-action="approve" data-commit-id="${escapeHtml(commit.id)}">Approve</button>
          <button class="reject" data-action="reject" data-commit-id="${escapeHtml(commit.id)}">Reject</button>
        </div>
      `
      : "";
  const contentPreview = JSON.stringify(commit.content, null, 2);
  return `
    <article class="vote-card">
      <div class="vote-card-header">
        <div>
          <h3>${escapeHtml(commit.message)}</h3>
          <div class="commit-meta">
            Branch: ${escapeHtml(commit.branch)}<br />
            Author: ${escapeHtml(commit.author)}<br />
            Commit: ${escapeHtml(commit.id)}<br />
            Approvals: ${commit.approve_weight}/${commit.approval_target} needed<br />
            Votes: ${commit.vote_count}
          </div>
        </div>
        <div class="countdown ${countdown.expired ? "expired" : ""}">${escapeHtml(countdown.label)}</div>
      </div>
      <span class="commit-status status-${escapeHtml(commit.status)}">${escapeHtml(commit.status)}</span>
      <pre>${escapeHtml(contentPreview)}</pre>
      ${voteButtons}
    </article>
  `;
}

function renderVoting() {
  const pendingCommits = state.commits.filter((commit) => commit.status === "pending");
  document.getElementById("votingSummary").textContent =
    pendingCommits.length > 0
      ? `${pendingCommits.length} proposal(s) awaiting votes`
      : "No proposals currently awaiting votes.";
  document.getElementById("votingList").innerHTML =
    pendingCommits.length > 0
      ? pendingCommits.map(votingCard).join("")
      : `<div class="status-box">No pending proposals right now.</div>`;
}

function renderRepoView() {
  document.querySelectorAll(".repo-tab").forEach((button) => {
    button.classList.toggle("is-active", button.dataset.repoView === state.activeRepoView);
  });
  document.querySelectorAll(".repo-view").forEach((panel) => {
    panel.classList.toggle("is-active", panel.dataset.repoPanel === state.activeRepoView);
  });

  renderExplorer();
  renderCommitList();
  renderBranchList();
  renderGovernancePanel();
}

async function refresh({ silent = false } = {}) {
  if (state.refreshInFlight) {
    return;
  }
  state.refreshInFlight = true;
  try {
    const [summary, peers, commitsResponse, branchesResponse] = await Promise.all([
      api("/api/state"),
      api("/api/peers"),
      api("/api/commits"),
      api("/api/branches"),
    ]);

    state.summary = summary;
    state.commits = commitsResponse.commits;
    state.branches = branchesResponse.branches;

    renderNodeSummary(summary);
    renderPeers(peers.peers || []);
    renderBranchSelect(state.branches);
    renderRepoView();
    renderVoting();
  } catch (error) {
    if (!silent) {
      throw error;
    }
  } finally {
    state.refreshInFlight = false;
  }
}

async function connectMetaMask() {
  if (!window.ethereum) {
    throw new Error("MetaMask is not available in this browser.");
  }

  const accounts = await window.ethereum.request({ method: "eth_requestAccounts" });
  if (!accounts || accounts.length === 0) {
    throw new Error("No MetaMask account was returned.");
  }

  const walletAddress = accounts[0];
  const challengeResponse = await api("/api/auth/challenge", {
    method: "POST",
    body: JSON.stringify({ wallet_address: walletAddress }),
  });
  const challenge = challengeResponse.challenge;
  const signature = await window.ethereum.request({
    method: "personal_sign",
    params: [challenge, walletAddress],
  });
  const recoveredAddress = await window.ethereum.request({
    method: "personal_ecRecover",
    params: [challenge, signature],
  });

  const session = await api("/api/auth/login-metamask", {
    method: "POST",
    body: JSON.stringify({
      wallet_address: walletAddress,
      challenge,
      signature,
      recovered_address: recoveredAddress,
    }),
  });

  if (!session.verified) {
    throw new Error("MetaMask login could not be verified.");
  }

  await api("/api/users/register-metamask", {
    method: "POST",
    body: JSON.stringify({
      wallet_address: walletAddress,
      role: document.getElementById("roleSelect").value || "developer",
      weight: Number(document.getElementById("weightInput").value || 1),
      display_name: document.getElementById("displayNameInput").value.trim(),
    }),
  });

  saveWallet({ ...session });
  renderWallet("MetaMask wallet connected.");
  await refresh();
}

function requireMetaMaskSession() {
  if (state.wallet?.auth_provider !== "metamask" || !state.wallet?.wallet_address) {
    throw new Error("Connect MetaMask first.");
  }
}

async function signMetaMaskAction(label, payload) {
  if (!window.ethereum || state.wallet?.auth_provider !== "metamask") {
    throw new Error("MetaMask is not connected.");
  }
  const timestamp = new Date().toISOString();
  const message = `${label}\n${JSON.stringify({ ...payload, timestamp })}`;
  const signature = await window.ethereum.request({
    method: "personal_sign",
    params: [message, state.wallet.wallet_address],
  });
  const recoveredAddress = await window.ethereum.request({
    method: "personal_ecRecover",
    params: [message, signature],
  });
  return { signature, recoveredAddress, timestamp };
}

async function registerUser() {
  requireMetaMaskSession();
  const user = await api("/api/users/register-metamask", {
    method: "POST",
    body: JSON.stringify({
      wallet_address: state.wallet.wallet_address,
      role: document.getElementById("roleSelect").value,
      weight: Number(document.getElementById("weightInput").value || 1),
      display_name: document.getElementById("displayNameInput").value.trim(),
    }),
  });
  renderWallet(`Registered ${user.display_name || user.wallet_address} as ${user.role}.`);
  await refresh();
}

async function createBranch() {
  await api("/api/branches", {
    method: "POST",
    body: JSON.stringify({
      name: document.getElementById("branchNameInput").value.trim(),
      from_branch: document.getElementById("fromBranchInput").value.trim() || null,
      description: document.getElementById("branchDescriptionInput").value.trim(),
      consensus_type: document.getElementById("consensusTypeSelect").value,
      required_votes: Number(document.getElementById("requiredVotesInput").value || 1),
      threshold: Number(document.getElementById("thresholdInput").value || 2),
      vote_window_seconds: Number(document.getElementById("voteWindowInput").value || 300),
      eligible_voters: document
        .getElementById("eligibleRolesInput")
        .value.split(",")
        .map((value) => value.trim())
        .filter(Boolean),
    }),
  });
  await refresh();
}

async function proposeCommit() {
  requireMetaMaskSession();
  const branchName = document.getElementById("commitBranchInput").value.trim();
  const message = document.getElementById("commitMessageInput").value.trim();
  const content = parseContentInput();
  const signed = await signMetaMaskAction("dvcs-commit-proposal", {
    branch_name: branchName,
    message,
    content,
  });
  await api("/api/commits/propose", {
    method: "POST",
    body: JSON.stringify({
      auth_provider: "metamask",
      wallet_address: state.wallet.wallet_address,
      branch_name: branchName,
      message,
      content,
      signature: signed.signature,
      recovered_address: signed.recoveredAddress,
      timestamp: signed.timestamp,
    }),
  });
  await refresh();
  setActiveTab("voting");
}

async function castVote(commitId, vote) {
  requireMetaMaskSession();
  const signed = await signMetaMaskAction("dvcs-vote", {
    commit_id: commitId,
    vote,
  });
  await api("/api/votes/cast", {
    method: "POST",
    body: JSON.stringify({
      auth_provider: "metamask",
      wallet_address: state.wallet.wallet_address,
      commit_id: commitId,
      vote,
      signature: signed.signature,
      recovered_address: signed.recoveredAddress,
      timestamp: signed.timestamp,
    }),
  });
  await refresh();
}

async function addPeer() {
  const peerUrl = document.getElementById("peerUrlInput").value.trim();
  if (!peerUrl) {
    throw new Error("Enter a peer URL.");
  }
  await api("/api/peers/add", {
    method: "POST",
    body: JSON.stringify({ peer_url: peerUrl }),
  });
  await refresh();
}

async function syncPeer() {
  const peerUrl = document.getElementById("peerUrlInput").value.trim();
  if (!peerUrl) {
    throw new Error("Enter a peer URL.");
  }
  await api("/api/network/sync", {
    method: "POST",
    body: JSON.stringify({ peer_url: peerUrl }),
  });
  await refresh();
}

function setActiveTab(tabName) {
  state.activeTab = tabName;
  document.querySelectorAll(".tab-button").forEach((button) => {
    button.classList.toggle("is-active", button.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("is-active", panel.dataset.panel === tabName);
  });
}

function setRepoView(viewName) {
  state.activeRepoView = viewName;
  renderRepoView();
}

function startAutoRefresh() {
  if (state.refreshTimer) {
    clearInterval(state.refreshTimer);
  }
  state.refreshTimer = window.setInterval(() => {
    refresh({ silent: true });
  }, AUTO_REFRESH_MS);
}

function wireEvents() {
  document.getElementById("connectMetaMaskBtn").addEventListener("click", onClick(connectMetaMask));
  document.getElementById("registerUserBtn").addEventListener("click", onClick(registerUser));
  document.getElementById("createBranchBtn").addEventListener("click", onClick(createBranch));
  document.getElementById("proposeCommitBtn").addEventListener("click", onClick(proposeCommit));
  document.getElementById("addPeerBtn").addEventListener("click", onClick(addPeer));
  document.getElementById("syncPeerBtn").addEventListener("click", onClick(syncPeer));
  document.getElementById("refreshBtn").addEventListener("click", onClick(() => refresh()));
  document.getElementById("explorerBranchSelect").addEventListener("change", (event) => {
    state.selectedExplorerBranch = event.target.value;
    state.selectedFilePath = null;
    renderRepoView();
  });
  document.querySelectorAll(".tab-button").forEach((button) => {
    button.addEventListener("click", () => setActiveTab(button.dataset.tab));
  });
  document.querySelectorAll(".repo-tab").forEach((button) => {
    button.addEventListener("click", () => setRepoView(button.dataset.repoView));
  });
  document.getElementById("fileTree").addEventListener("click", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLElement)) {
      return;
    }
    const path = target.dataset.filePath;
    if (!path) {
      return;
    }
    state.selectedFilePath = path;
    renderExplorer();
  });
  document.getElementById("votingList").addEventListener("click", async (event) => {
    const target = event.target;
    if (!(target instanceof HTMLElement)) {
      return;
    }
    const action = target.dataset.action;
    const commitId = target.dataset.commitId;
    if (!action || !commitId) {
      return;
    }
    try {
      await castVote(commitId, action);
    } catch (error) {
      alert(error.message);
    }
  });

  if (window.ethereum) {
    window.ethereum.on("accountsChanged", async (accounts) => {
      if (!accounts || accounts.length === 0) {
        state.wallet = null;
        localStorage.removeItem("dvcs-wallet");
        renderWallet("MetaMask disconnected.");
        return;
      }
      if (state.wallet) {
        saveWallet({
          ...state.wallet,
          wallet_address: accounts[0],
          auth_provider: "metamask",
        });
        renderWallet("MetaMask account changed. Re-register if needed.");
      }
      await refresh({ silent: true });
    });
  }
}

function onClick(handler) {
  return async () => {
    try {
      await handler();
    } catch (error) {
      alert(error.message);
    }
  };
}

renderWallet();
wireEvents();
startAutoRefresh();
refresh().catch((error) => {
  document.getElementById("nodeSummary").textContent = error.message;
});
window.setInterval(() => {
  if (state.commits.length > 0) {
    renderVoting();
  }
}, 1000);
