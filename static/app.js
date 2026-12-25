(() => {
  "use strict";

  const state = {
    config: null,
    workspaceId: null,
    view: "channels", // "channels" | "users"
    snapshot: null,
    selectedChannelId: null,
    selectedUserId: null,
    selectedJoinedIds: new Set(),
    selectedAvailableIds: new Set(),
    loading: false,
    busy: false,
    lastError: "",
  };

  const els = {
    workspaceSelect: document.getElementById("workspaceSelect"),
    workspaceModeBadge: document.getElementById("workspaceModeBadge"),
    tabChannels: document.getElementById("tabChannels"),
    tabUsers: document.getElementById("tabUsers"),
    btnRefresh: document.getElementById("btnRefresh"),
    btnAudit: document.getElementById("btnAudit"),
    btnSettings: document.getElementById("btnSettings"),
    bannerArea: document.getElementById("bannerArea"),

    sidebarTitle: document.getElementById("sidebarTitle"),
    sidebarCount: document.getElementById("sidebarCount"),
    sidebarSearch: document.getElementById("sidebarSearch"),
    channelFilters: document.getElementById("channelFilters"),
    channelTypeFilter: document.getElementById("channelTypeFilter"),
    chkShowArchived: document.getElementById("chkShowArchived"),
    userFilters: document.getElementById("userFilters"),
    chkShowWorkSpaceUsers: document.getElementById("chkShowWorkSpaceUsers"),
    chkShowGuests: document.getElementById("chkShowGuests"),
    chkShowExternal: document.getElementById("chkShowExternal"),
    chkShowBots: document.getElementById("chkShowBots"),
    chkShowDeactivated: document.getElementById("chkShowDeactivated"),
    sidebarList: document.getElementById("sidebarList"),
    sidebarFooter: document.getElementById("sidebarFooter"),

    detailPlaceholder: document.getElementById("detailPlaceholder"),
    detailLoading: document.getElementById("detailLoading"),
    detailError: document.getElementById("detailError"),
    detailErrorText: document.getElementById("detailErrorText"),
    btnRetryLoad: document.getElementById("btnRetryLoad"),
    btnErrorOpenSettings: document.getElementById("btnErrorOpenSettings"),
    detailContent: document.getElementById("detailContent"),
    detailHeader: document.getElementById("detailHeader"),
    detailWarning: document.getElementById("detailWarning"),
    channelMemberFilters: document.getElementById("channelMemberFilters"),
    chkFilterWorkspaceUsers: document.getElementById("chkFilterWorkspaceUsers"),
    chkFilterGuests: document.getElementById("chkFilterGuests"),
    chkFilterExternal: document.getElementById("chkFilterExternal"),
    chkFilterBots: document.getElementById("chkFilterBots"),
    dualPanels: document.getElementById("dualPanels"),

    joinedTitle: document.getElementById("joinedTitle"),
    joinedCount: document.getElementById("joinedCount"),
    joinedSearch: document.getElementById("joinedSearch"),
    chkSelectAllJoined: document.getElementById("chkSelectAllJoined"),
    btnBulkRemove: document.getElementById("btnBulkRemove"),
    joinedList: document.getElementById("joinedList"),

    availableTitle: document.getElementById("availableTitle"),
    availableCount: document.getElementById("availableCount"),
    availableSearch: document.getElementById("availableSearch"),
    chkSelectAllAvailable: document.getElementById("chkSelectAllAvailable"),
    btnBulkAdd: document.getElementById("btnBulkAdd"),
    availableList: document.getElementById("availableList"),

    settingsModal: document.getElementById("settingsModal"),
    settingsConfigInfo: document.getElementById("settingsConfigInfo"),
    workspaceSettingsList: document.getElementById("workspaceSettingsList"),
    btnReloadConfig: document.getElementById("btnReloadConfig"),
    btnNewWorkspace: document.getElementById("btnNewWorkspace"),
    workspaceForm: document.getElementById("workspaceForm"),
    workspaceFormTitle: document.getElementById("workspaceFormTitle"),
    wsFormOriginalId: document.getElementById("wsFormOriginalId"),
    wsFormId: document.getElementById("wsFormId"),
    wsFormName: document.getElementById("wsFormName"),
    wsFormMode: document.getElementById("wsFormMode"),
    wsFormTokenField: document.getElementById("wsFormTokenField"),
    wsFormToken: document.getElementById("wsFormToken"),
    wsFormTokenHint: document.getElementById("wsFormTokenHint"),
    wsFormDescription: document.getElementById("wsFormDescription"),
    btnCancelWorkspaceForm: document.getElementById("btnCancelWorkspaceForm"),
    defIncludePrivate: document.getElementById("defIncludePrivate"),
    defIncludeArchived: document.getElementById("defIncludeArchived"),
    defIncludeBots: document.getElementById("defIncludeBots"),
    defIncludeDeactivated: document.getElementById("defIncludeDeactivated"),
    btnSaveDefaults: document.getElementById("btnSaveDefaults"),

    auditModal: document.getElementById("auditModal"),
    chkAuditCurrentOnly: document.getElementById("chkAuditCurrentOnly"),
    btnReloadAudit: document.getElementById("btnReloadAudit"),
    auditTableBody: document.getElementById("auditTableBody"),

    confirmModal: document.getElementById("confirmModal"),
    confirmModalTitle: document.getElementById("confirmModalTitle"),
    confirmMessage: document.getElementById("confirmMessage"),
    confirmPreview: document.getElementById("confirmPreview"),
    btnConfirmCancel: document.getElementById("btnConfirmCancel"),
    btnConfirmOk: document.getElementById("btnConfirmOk"),

    toastContainer: document.getElementById("toastContainer"),
  };

  let confirmResolver = null;

  const AVATAR_COLORS = [
    "#1264a3", "#007a5a", "#6f42c1", "#b04632", "#2b6cb0", "#8a5a00", "#1f7a8c", "#7c2d6a",
  ];

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function avatarColor(id) {
    let hash = 0;
    const text = String(id || "");
    for (let i = 0; i < text.length; i += 1) {
      hash = (hash * 31 + text.charCodeAt(i)) >>> 0;
    }
    return AVATAR_COLORS[hash % AVATAR_COLORS.length];
  }

  function userInitials(user) {
    const src = (user.real_name || user.display_name || user.name || "?").trim();
    const parts = src.split(/\s+/);
    if (parts.length >= 2) {
      return (parts[0][0] + parts[1][0]).toUpperCase();
    }
    return src.slice(0, 2).toUpperCase();
  }

  function renderAvatar(user, small = false) {
    const cls = small ? "avatar avatar-sm" : "avatar";
    if (user.avatar) {
      return `<img class="${cls}" src="${escapeHtml(user.avatar)}" alt="">`;
    }
    return `<span class="${cls}" style="background:${avatarColor(user.id)}" aria-hidden="true">${escapeHtml(userInitials(user))}</span>`;
  }

  function toast(message, type = "info") {
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    els.toastContainer.appendChild(el);
    window.setTimeout(() => {
      el.remove();
    }, type === "error" ? 6000 : 3800);
  }

  function openModal(id) {
    const modal = document.getElementById(id);
    if (modal) modal.hidden = false;
  }

  function closeModal(id) {
    const modal = document.getElementById(id);
    if (modal) modal.hidden = true;
    if (id === "confirmModal" && confirmResolver) {
      const resolve = confirmResolver;
      confirmResolver = null;
      resolve(false);
    }
  }

  function showConfirm(title, message, items = [], danger = false) {
    els.confirmModalTitle.textContent = title;
    els.confirmMessage.textContent = message;
    if (items.length > 0) {
      const previewItems = items.slice(0, 20).map((t) => `<li>${escapeHtml(t)}</li>`).join("");
      const more = items.length > 20 ? `<li>…ほか ${items.length - 20} 件</li>` : "";
      els.confirmPreview.innerHTML = `<ul>${previewItems}${more}</ul>`;
      els.confirmPreview.hidden = false;
    } else {
      els.confirmPreview.innerHTML = "";
      els.confirmPreview.hidden = true;
    }
    els.btnConfirmOk.className = danger ? "btn btn-danger" : "btn btn-primary";
    openModal("confirmModal");
    return new Promise((resolve) => {
      confirmResolver = resolve;
    });
  }

  async function apiFetch(url, options = {}) {
    const opts = { ...options, headers: { ...(options.headers || {}) } };
    if (opts.body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    const resp = await fetch(url, opts);
    let data = {};
    try {
      data = await resp.json();
    } catch {
      data = { ok: false, error: `応答の解析に失敗しました (HTTP ${resp.status})` };
    }
    if (!resp.ok) {
      const err = new Error(data.error || `HTTP ${resp.status}`);
      err.data = data;
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  function currentWorkspaceMeta() {
    if (!state.config || !state.workspaceId) return null;
    return state.config.workspaces.find((w) => w.id === state.workspaceId) || null;
  }

  function applyDefaultFiltersFromConfig() {
    const defaults = state.config?.defaults || {};
    els.chkShowArchived.checked = Boolean(defaults.include_archived_channels);
    els.chkShowBots.checked = Boolean(defaults.include_bots);
    els.chkShowDeactivated.checked = Boolean(defaults.include_deactivated);
  }

  function renderWorkspaceSwitcher() {
    const workspaces = state.config?.workspaces || [];
    els.workspaceSelect.innerHTML = "";
    if (workspaces.length === 0) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "(ワークスペース未登録)";
      els.workspaceSelect.appendChild(opt);
      els.workspaceModeBadge.textContent = "";
      els.workspaceModeBadge.className = "badge badge-mode";
      return;
    }
    for (const ws of workspaces) {
      const opt = document.createElement("option");
      opt.value = ws.id;
      opt.textContent = ws.name;
      els.workspaceSelect.appendChild(opt);
    }
    if (!workspaces.some((w) => w.id === state.workspaceId)) {
      state.workspaceId = workspaces[0].id;
    }
    els.workspaceSelect.value = state.workspaceId;
    const meta = currentWorkspaceMeta();
    if (meta) {
      const isDemo = meta.mode === "demo";
      els.workspaceModeBadge.textContent = isDemo ? "デモ" : "Slack API";
      els.workspaceModeBadge.className = `badge badge-mode ${isDemo ? "demo" : "slack"}`;
    }
  }

  function renderBanners() {
    const banners = [];
    const meta = currentWorkspaceMeta();
    if (state.config?.using_default_demo) {
      banners.push({
        cls: "banner-info",
        text: "config.json が未作成のため、サンプルのデモモードで起動しています。「設定」画面から実Slackワークスペースを追加して config.json を作成できます。",
        action: null,
      });
    }
    if (meta && meta.mode === "demo") {
      banners.push({
        cls: "",
        text: `現在「${meta.name}」をデモモードで表示しています（変更はローカルメモリ上のみで実際のSlackには反映されません）。`,
        action: { label: "デモ状態をリセット", onClick: handleResetDemo },
      });
    }
    if (state.snapshot?.warnings?.length) {
      for (const w of state.snapshot.warnings) {
        banners.push({ cls: "", text: w, action: null });
      }
    }

    els.bannerArea.innerHTML = "";
    if (banners.length === 0) {
      els.bannerArea.hidden = true;
      return;
    }
    els.bannerArea.hidden = false;
    for (const b of banners) {
      const row = document.createElement("div");
      row.className = `banner ${b.cls}`;
      const span = document.createElement("span");
      span.textContent = b.text;
      row.appendChild(span);
      if (b.action) {
        const btn = document.createElement("button");
        btn.className = "btn btn-secondary btn-sm";
        btn.textContent = b.action.label;
        btn.addEventListener("click", b.action.onClick);
        row.appendChild(btn);
      }
      els.bannerArea.appendChild(row);
    }
  }

  function formatTimestamp(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString("ja-JP", { hour12: false });
  }

  function getFilteredChannels() {
    const channels = state.snapshot?.channels || [];
    const query = els.sidebarSearch.value.trim().toLowerCase();
    const typeFilter = els.channelTypeFilter.value;
    const showArchived = els.chkShowArchived.checked;

    return channels.filter((ch) => {
      if (!showArchived && ch.is_archived) return false;
      if (typeFilter === "public" && ch.is_private) return false;
      if (typeFilter === "private" && !ch.is_private) return false;
      if (typeFilter === "connect" && !ch.is_ext_shared && !ch.is_pending_ext_shared) return false;
      if (query) {
        const hay = `${ch.name} ${ch.topic} ${ch.purpose} ${ch.id}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });
  }

  function getFilteredUsers(includeAll = false) {
    const users = state.snapshot?.users || [];
    const query = includeAll ? "" : els.sidebarSearch.value.trim().toLowerCase();
    const showMembers = els.chkShowWorkSpaceUsers.checked;
    const showGuests = els.chkShowGuests.checked;
    const showExternal = els.chkShowExternal.checked;
    const showBots = els.chkShowBots.checked;
    const showDeactivated = els.chkShowDeactivated.checked;

    return users.filter((u) => {
      if (!showDeactivated && u.deleted) return false;
      if (u.is_external || u.is_external_unverified) {
        if (!showExternal) return false;
      } else if (u.is_bot) {
        if (!showBots) return false;
      } else if (u.is_guest) {
        if (!showGuests) return false;
      } else {
        if (!showMembers) return false;
      }
      if (query) {
        const hay = `${u.real_name} ${u.display_name} ${u.name} ${u.email} ${u.title} ${u.id}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });
  }

  function getUserChannelCountMap() {
    const counts = new Map();
    const showArchived = els.chkShowArchived.checked;
    for (const ch of state.snapshot?.channels || []) {
      if (!showArchived && ch.is_archived) continue;
      if (!ch.members_accessible) continue;
      for (const uid of ch.members || []) {
        counts.set(uid, (counts.get(uid) || 0) + 1);
      }
    }
    return counts;
  }

  function renderSidebar() {
    if (!state.snapshot) {
      els.sidebarList.innerHTML = "";
      els.sidebarCount.textContent = "0";
      els.sidebarFooter.textContent = "";
      return;
    }

    const isChView = state.view === "channels";
    els.sidebarTitle.textContent = isChView ? "チャンネル一覧" : "ユーザー一覧";
    els.channelFilters.hidden = !isChView;
    els.userFilters.hidden = isChView;
    els.sidebarSearch.placeholder = isChView
      ? "チャンネル名・トピックで検索..."
      : "名前・メール・@IDで検索...";

    if (isChView) {
      const channels = getFilteredChannels();
      els.sidebarCount.textContent = String(channels.length);
      if (channels.length === 0) {
        els.sidebarList.innerHTML = `<li class="panel-empty">条件に一致するチャンネルがありません。</li>`;
      } else {
        els.sidebarList.innerHTML = channels
          .map((ch) => {
            const active = ch.id === state.selectedChannelId ? "active" : "";
            const prefix = ch.is_private ? "🔒" : "#";
            const countLabel = ch.members_accessible ? `${ch.num_members}` : "?";
            const connectBadges = renderChannelConnectBadges(ch);
            const archBadge = ch.is_archived ? `<span class="badge badge-archived">アーカイブ</span>` : "";
            return `
              <li class="sidebar-item ${active}" data-id="${escapeHtml(ch.id)}" role="option" aria-selected="${active ? "true" : "false"}">
                <div class="sidebar-item-main">
                  <span class="ch-prefix" aria-hidden="true">${prefix}</span>
                  <div class="sidebar-item-text">
                    <div class="sidebar-item-title"><span class="sidebar-item-label">${escapeHtml(ch.name)}</span>${connectBadges}${archBadge}</div>
                    <div class="sidebar-item-sub">${escapeHtml(ch.topic || ch.purpose || ch.id)}</div>
                  </div>
                </div>
                <div class="sidebar-item-meta">
                  <span class="count-pill" title="参加人数">${countLabel}</span>
                </div>
              </li>`;
          })
          .join("");
      }
    } else {
      const users = getFilteredUsers(false);
      const countMap = getUserChannelCountMap();
      els.sidebarCount.textContent = String(users.length);
      if (users.length === 0) {
        els.sidebarList.innerHTML = `<li class="panel-empty">条件に一致するユーザーがありません。</li>`;
      } else {
        els.sidebarList.innerHTML = users
          .map((u) => {
            const active = u.id === state.selectedUserId ? "active" : "";
            const badges = [];
            if (u.is_single_channel_guest) {
              badges.push(`<span class="badge badge-guest" title="シングルチャンネルゲスト（1チャンネルのみ所属可能）">シングルゲスト</span>`);
            } else if (u.is_guest) {
              badges.push(`<span class="badge badge-guest">ゲスト</span>`);
            }
            if (u.is_bot) badges.push(`<span class="badge badge-bot">Bot</span>`);
            if (u.deleted) badges.push(`<span class="badge badge-deleted">無効</span>`);
            const sub = u.email || (u.name ? `@${u.name}` : u.id);
            return `
              <li class="sidebar-item ${active}" data-id="${escapeHtml(u.id)}" role="option" aria-selected="${active ? "true" : "false"}">
                <div class="sidebar-item-main">
                  ${renderAvatar(u, true)}
                  <div class="sidebar-item-text">
                    <div class="sidebar-item-title"><span class="sidebar-item-label">${escapeHtml(u.real_name || u.name)}</span>${badges.join("")}</div>
                    <div class="sidebar-item-sub">${escapeHtml(sub)}</div>
                  </div>
                </div>
                <div class="sidebar-item-meta">
                  <span class="count-pill" title="参加チャンネル数">${countMap.get(u.id) || 0}</span>
                </div>
              </li>`;
          })
          .join("");
      }
    }

    const sdkText = state.snapshot.sdk ? ` (${state.snapshot.sdk})` : "";
    els.sidebarFooter.textContent = `取得時刻: ${formatTimestamp(state.snapshot.fetched_at)}${sdkText}`;
  }

  function resetDetailScroll() {
    els.joinedList.scrollTop = 0;
    els.availableList.scrollTop = 0;
    if (els.dualPanels) els.dualPanels.scrollTop = 0;
  }

  function clearSelections() {
    state.selectedJoinedIds.clear();
    state.selectedAvailableIds.clear();
    els.chkSelectAllJoined.checked = false;
    els.chkSelectAllAvailable.checked = false;
  }

  function matchesChannelMemberTypeFilter(user) {
    if (user.is_external || user.is_external_unverified) {
      return els.chkFilterExternal.checked;
    }
    if (user.is_bot) return els.chkFilterBots.checked;
    if (user.is_guest) return els.chkFilterGuests.checked;
    return els.chkFilterWorkspaceUsers.checked;
  }

  function renderDetail() {
    if (state.loading) {
      els.detailPlaceholder.hidden = true;
      els.detailError.hidden = true;
      els.detailContent.hidden = true;
      els.detailLoading.hidden = false;
      return;
    }
    els.detailLoading.hidden = true;

    if (state.lastError) {
      els.detailPlaceholder.hidden = true;
      els.detailContent.hidden = true;
      els.detailErrorText.textContent = state.lastError;
      els.detailError.hidden = false;
      return;
    }
    els.detailError.hidden = true;

    if (!state.snapshot) {
      els.detailContent.hidden = true;
      els.detailPlaceholder.hidden = false;
      return;
    }

    if (state.view === "channels") {
      renderChannelDetail();
    } else {
      renderUserDetail();
    }
  }

  function renderChannelConnectBadges(ch) {
    if (ch.is_ext_shared) {
      return `<span class="badge badge-connect" title="外部ワークスペースと共有中（Slack Connect）">Slack Connect</span>`;
    }
    if (ch.is_pending_ext_shared) {
      return `<span class="badge badge-connect-pending" title="外部ワークスペース共有の承認待ち">Slack Connect (承認待ち)</span>`;
    }
    if (ch.is_shared) {
      return `<span class="badge badge-shared" title="ワークスペース間共有チャンネル">共有</span>`;
    }
    return "";
  }

  function renderUserBadges(u) {
    const out = [];
    if (u.is_admin) out.push(`<span class="badge badge-admin">管理者</span>`);
    if (u.is_single_channel_guest) {
      out.push(`<span class="badge badge-guest" title="シングルチャンネルゲスト（1チャンネルのみ所属可能）">シングルゲスト</span>`);
    } else if (u.is_guest) {
      out.push(`<span class="badge badge-guest">ゲスト</span>`);
    }
    if (u.is_bot) out.push(`<span class="badge badge-bot">Bot</span>`);
    if (u.is_external) out.push(`<span class="badge badge-connect">外部ユーザー</span>`);
    else if (u.is_external_unverified) {
      out.push(`<span class="badge badge-connect-pending">Slack Connect参加者</span>`);
    }
    if (u.profile_unavailable) {
      out.push(`<span class="badge">プロフィール未取得</span>`);
    }
    if (u.deleted) out.push(`<span class="badge badge-deleted">無効</span>`);
    return out.join(" ");
  }

  function renderChannelDetail() {
    const ch = (state.snapshot.channels || []).find((c) => c.id === state.selectedChannelId);
    if (!ch) {
      els.detailContent.hidden = true;
      els.detailPlaceholder.hidden = false;
      els.detailPlaceholder.querySelector("p").textContent = "左の一覧からチャンネルを選択してください。";
      return;
    }
    els.detailPlaceholder.hidden = true;
    els.detailContent.hidden = false;
    els.channelMemberFilters.hidden = false;

    const typeBadge = ch.is_private
      ? `<span class="badge badge-private">🔒 プライベート</span>`
      : `<span class="badge badge-public"># パブリック</span>`;
    const connectBadge = renderChannelConnectBadges(ch);
    const archivedBadge = ch.is_archived ? `<span class="badge badge-archived">アーカイブ済み</span>` : "";
    const sub = [ch.topic, ch.purpose].filter(Boolean).join(" / ") || "トピック・説明は未設定です。";

    els.detailHeader.innerHTML = `
      <div class="detail-header-main">
        <span class="ch-prefix" style="width:36px;height:36px;font-size:18px">${ch.is_private ? "🔒" : "#"}</span>
        <div>
          <div class="detail-title-row">
            <h2 class="detail-title">${escapeHtml(ch.name)}</h2>
            ${typeBadge} ${connectBadge} ${archivedBadge}
          </div>
          <p class="detail-sub">${escapeHtml(sub)}</p>
        </div>
      </div>
      <div class="detail-meta-right">
        <span class="detail-id">${escapeHtml(ch.id)}</span>
        <span class="detail-sub">参加中: <strong>${ch.members_accessible ? ch.num_members : "取得不可"}</strong> 名</span>
      </div>`;

    const notices = [];
    if (ch.is_ext_shared) {
      const teamCount = Array.isArray(ch.shared_team_ids) ? ch.shared_team_ids.length : 0;
      const teamNote = teamCount > 1 ? `（共有ワークスペース数: ${teamCount}）` : "";
      notices.push(`🔗 Slack Connect（外部ワークスペース共有）チャンネルです${teamNote}。ユーザーの追加・削除時は共有先組織への影響にご注意ください。`);
    } else if (ch.is_pending_ext_shared) {
      notices.push("🔗 Slack Connect の承認待ちチャンネルです。");
    }
    if (!ch.members_accessible) {
      notices.push(`⚠ ${ch.members_error || "このチャンネルのユーザー一覧を取得できません。"}`);
    } else if (ch.is_archived) {
      notices.push("ℹ アーカイブ済みチャンネルのため、ユーザーの追加・削除はできません。");
    } else if (ch.name === "general") {
      notices.push("ℹ #general はデフォルトチャンネルのため、ユーザーの削除はSlackの仕様で制限されています（追加は可能です）。");
    }
    if (notices.length > 0) {
      els.detailWarning.hidden = false;
      els.detailWarning.textContent = notices.join(" ");
    } else {
      els.detailWarning.hidden = true;
    }

    const memberSet = new Set(ch.members || []);
    const showDeactivated = els.chkShowDeactivated.checked;
    const users = state.snapshot.users || [];

    const joinedQuery = els.joinedSearch.value.trim().toLowerCase();
    const availQuery = els.availableSearch.value.trim().toLowerCase();

    const joined = users.filter((u) => {
      if (!memberSet.has(u.id)) return false;
      if (!matchesChannelMemberTypeFilter(u)) return false;
      if (joinedQuery) {
        const hay = `${u.real_name} ${u.display_name} ${u.name} ${u.email} ${u.title} ${u.id}`.toLowerCase();
        if (!hay.includes(joinedQuery)) return false;
      }
      return true;
    });

    const available = users.filter((u) => {
      if (memberSet.has(u.id)) return false;
      if (u.is_external || u.is_external_unverified) return false;
      if (!matchesChannelMemberTypeFilter(u)) return false;
      if (!showDeactivated && u.deleted) return false;
      if (availQuery) {
        const hay = `${u.real_name} ${u.display_name} ${u.name} ${u.email} ${u.title} ${u.id}`.toLowerCase();
        if (!hay.includes(availQuery)) return false;
      }
      return true;
    });

    els.joinedTitle.textContent = "参加中のユーザー";
    els.availableTitle.textContent = "未参加のユーザー";
    els.joinedSearch.placeholder = "参加中ユーザーを絞り込み...";
    els.availableSearch.placeholder = "追加候補ユーザーを絞り込み...";
    els.joinedCount.textContent = ch.members_accessible ? String(joined.length) : "-";
    els.availableCount.textContent = ch.members_accessible ? String(available.length) : "-";

    const canRemove = ch.members_accessible && !ch.is_archived && ch.name !== "general" && !state.busy;
    const canAdd = ch.members_accessible && !ch.is_archived && !state.busy;

    if (!ch.members_accessible) {
      els.joinedList.innerHTML = `<div class="panel-empty">ユーザー一覧を取得できませんでした。</div>`;
      els.availableList.innerHTML = `<div class="panel-empty">ユーザー一覧を取得できるチャンネルで操作してください。</div>`;
    } else {
      els.joinedList.innerHTML = joined.length
        ? joined.map((u) => renderMemberRow(u, state.selectedJoinedIds, "remove", canRemove)).join("")
        : `<div class="panel-empty">該当する参加ユーザーがいません。</div>`;
      els.availableList.innerHTML = available.length
        ? available.map((u) => renderMemberRow(u, state.selectedAvailableIds, "add", canAdd)).join("")
        : `<div class="panel-empty">追加できる未参加ユーザーがいません。</div>`;
    }

    syncBulkButtons(
      joined.map((u) => u.id),
      available.map((u) => u.id),
      canRemove,
      canAdd
    );
  }

  function renderMemberRow(user, selectedSet, action, enabled) {
    const isChecked = selectedSet.has(user.id);
    const subParts = [];
    if (user.display_name && user.display_name !== user.real_name) subParts.push(`@${user.display_name}`);
    else if (user.name) subParts.push(`@${user.name}`);
    if (user.email) subParts.push(user.email);
    if (user.title) subParts.push(user.title);
    const btnCls = action === "add" ? "btn-primary-outline" : "btn-danger-outline";
    const btnText = action === "add" ? "＋ 追加" : "削除";
    return `
      <div class="item-row ${isChecked ? "selected" : ""}">
        <input type="checkbox" class="item-checkbox" data-panel="${action === "add" ? "available" : "joined"}" data-id="${escapeHtml(user.id)}" ${isChecked ? "checked" : ""} ${enabled ? "" : "disabled"}>
        ${renderAvatar(user, true)}
        <div class="item-info">
          <div class="item-name-row">
            <span class="item-name">${escapeHtml(user.real_name || user.name)}</span>
            ${renderUserBadges(user)}
          </div>
          <div class="item-sub">${escapeHtml(subParts.join(" · ") || user.id)}</div>
        </div>
        <button class="btn ${btnCls} btn-sm" data-row-action="${action}" data-id="${escapeHtml(user.id)}" ${enabled ? "" : "disabled"}>${btnText}</button>
      </div>`;
  }

  function renderUserDetail() {
    const user = (state.snapshot.users || []).find((u) => u.id === state.selectedUserId);
    if (!user) {
      els.detailContent.hidden = true;
      els.detailPlaceholder.hidden = false;
      els.detailPlaceholder.querySelector("p").textContent = "左の一覧からユーザーを選択してください。";
      return;
    }
    els.detailPlaceholder.hidden = true;
    els.detailContent.hidden = false;
    els.channelMemberFilters.hidden = true;

    const sub = [
      user.display_name ? `@${user.display_name}` : user.name ? `@${user.name}` : "",
      user.email,
      user.title,
    ].filter(Boolean).join(" · ") || "プロフィール詳細なし";

    const showArchived = els.chkShowArchived.checked;
    const channels = (state.snapshot.channels || []).filter((ch) => showArchived || !ch.is_archived);
    const accessibleChannels = channels.filter((ch) => ch.members_accessible);
    const joinedAll = accessibleChannels.filter((ch) => (ch.members || []).includes(user.id));
    const inaccessibleCount = channels.length - accessibleChannels.length;

    els.detailHeader.innerHTML = `
      <div class="detail-header-main">
        ${renderAvatar(user, false)}
        <div>
          <div class="detail-title-row">
            <h2 class="detail-title">${escapeHtml(user.real_name || user.name)}</h2>
            ${renderUserBadges(user)}
          </div>
          <p class="detail-sub">${escapeHtml(sub)}</p>
        </div>
      </div>
      <div class="detail-meta-right">
        <span class="detail-id">${escapeHtml(user.id)}</span>
        <span class="detail-sub">参加中: <strong>${joinedAll.length}</strong> チャンネル</span>
      </div>`;

    if (user.deleted) {
      els.detailWarning.hidden = false;
      els.detailWarning.textContent = "⚠ 無効化済みのアカウントです。チャンネルへの追加はできません。";
    } else if (user.is_external || user.is_external_unverified) {
      els.detailWarning.hidden = false;
      els.detailWarning.textContent = "ℹ Slack Connect参加者は未参加チャンネルの追加候補には含めていません。";
    } else if (inaccessibleCount > 0) {
      els.detailWarning.hidden = false;
      els.detailWarning.textContent = `ℹ ユーザー情報を取得できないチャンネルが ${inaccessibleCount} 件あるため、それらは一覧から除外されています。`;
    } else {
      els.detailWarning.hidden = true;
    }

    const joinedQuery = els.joinedSearch.value.trim().toLowerCase();
    const availQuery = els.availableSearch.value.trim().toLowerCase();

    const joined = accessibleChannels.filter((ch) => {
      if (!(ch.members || []).includes(user.id)) return false;
      if (joinedQuery) {
        const hay = `${ch.name} ${ch.topic} ${ch.purpose} ${ch.id}`.toLowerCase();
        if (!hay.includes(joinedQuery)) return false;
      }
      return true;
    });

    const available = (user.is_external || user.is_external_unverified)
      ? []
      : accessibleChannels.filter((ch) => {
      if ((ch.members || []).includes(user.id)) return false;
      if (ch.is_archived) return false;
      if (availQuery) {
        const hay = `${ch.name} ${ch.topic} ${ch.purpose} ${ch.id}`.toLowerCase();
        if (!hay.includes(availQuery)) return false;
      }
      return true;
    });

    els.joinedTitle.textContent = "参加中のチャンネル";
    els.availableTitle.textContent = "未参加のチャンネル";
    els.joinedSearch.placeholder = "参加中チャンネルを絞り込み...";
    els.availableSearch.placeholder = "追加候補チャンネルを絞り込み...";
    els.joinedCount.textContent = String(joined.length);
    els.availableCount.textContent = String(available.length);

    const canAdd =
      !user.deleted &&
      !user.is_external &&
      !user.is_external_unverified &&
      !state.busy;
    const canRemove = !state.busy;

    els.joinedList.innerHTML = joined.length
      ? joined
          .map((ch) =>
            renderChannelRow(
              ch,
              state.selectedJoinedIds,
              "remove",
              canRemove && !ch.is_archived && ch.name !== "general"
            )
          )
          .join("")
      : `<div class="panel-empty">該当する参加チャンネルがありません。</div>`;

    els.availableList.innerHTML = available.length
      ? available
          .map((ch) => renderChannelRow(ch, state.selectedAvailableIds, "add", canAdd))
          .join("")
      : `<div class="panel-empty">追加できる未参加チャンネルがありません。</div>`;

    const removableVisible = joined.filter((c) => !c.is_archived && c.name !== "general").map((c) => c.id);
    syncBulkButtons(removableVisible, available.map((c) => c.id), canRemove, canAdd);
  }

  function renderChannelRow(ch, selectedSet, action, enabled) {
    const isChecked = selectedSet.has(ch.id);
    const prefix = ch.is_private ? "🔒" : "#";
    const typeBadge = ch.is_private
      ? `<span class="badge badge-private">プライベート</span>`
      : `<span class="badge badge-public">パブリック</span>`;
    const connectBadge = renderChannelConnectBadges(ch);
    const archivedBadge = ch.is_archived ? `<span class="badge badge-archived">アーカイブ</span>` : "";
    const btnCls = action === "add" ? "btn-primary-outline" : "btn-danger-outline";
    const btnText = action === "add" ? "＋ 追加" : "削除";
    return `
      <div class="item-row ${isChecked ? "selected" : ""}">
        <input type="checkbox" class="item-checkbox" data-panel="${action === "add" ? "available" : "joined"}" data-id="${escapeHtml(ch.id)}" ${isChecked ? "checked" : ""} ${enabled ? "" : "disabled"}>
        <span class="ch-prefix" aria-hidden="true">${prefix}</span>
        <div class="item-info">
          <div class="item-name-row">
            <span class="item-name">${escapeHtml(ch.name)}</span>
            ${typeBadge} ${connectBadge} ${archivedBadge}
          </div>
          <div class="item-sub">${escapeHtml(ch.topic || ch.purpose || `${ch.num_members}名参加`)}</div>
        </div>
        <button class="btn ${btnCls} btn-sm" data-row-action="${action}" data-id="${escapeHtml(ch.id)}" ${enabled ? "" : "disabled"}>${btnText}</button>
      </div>`;
  }

  function syncBulkButtons(visibleJoinedIds, visibleAvailableIds, canRemove, canAdd) {
    const jCount = state.selectedJoinedIds.size;
    const aCount = state.selectedAvailableIds.size;
    els.btnBulkRemove.textContent = jCount > 0 ? `選択の${jCount}件を削除` : "選択を削除";
    els.btnBulkAdd.textContent = aCount > 0 ? `選択の${aCount}件を追加` : "選択を追加";
    els.btnBulkRemove.disabled = !canRemove || jCount === 0;
    els.btnBulkAdd.disabled = !canAdd || aCount === 0;

    els.chkSelectAllJoined.checked =
      visibleJoinedIds.length > 0 && visibleJoinedIds.every((id) => state.selectedJoinedIds.has(id));
    els.chkSelectAllAvailable.checked =
      visibleAvailableIds.length > 0 && visibleAvailableIds.every((id) => state.selectedAvailableIds.has(id));
    els.chkSelectAllJoined.disabled = !canRemove || visibleJoinedIds.length === 0;
    els.chkSelectAllAvailable.disabled = !canAdd || visibleAvailableIds.length === 0;
  }

  function applyLocalMembershipUpdate(channelIds, userIds, action) {
    if (!state.snapshot) return;
    for (const chId of channelIds) {
      const ch = state.snapshot.channels.find((c) => c.id === chId);
      if (!ch) continue;
      const set = new Set(ch.members || []);
      for (const uid of userIds) {
        if (action === "add") set.add(uid);
        else set.delete(uid);
      }
      ch.members = Array.from(set);
      if (ch.members_accessible) ch.num_members = ch.members.length;
    }
  }

  function reportBatchResult(actionLabel, result, labelResolver) {
    const okCount = (result.succeeded || []).length;
    const failed = result.failed || [];
    if (failed.length === 0) {
      toast(`${okCount}件を${actionLabel}しました。`, "success");
    } else if (okCount > 0) {
      const firstErr = failed[0];
      toast(
        `${okCount}件${actionLabel}成功、${failed.length}件失敗（例: ${labelResolver(firstErr.channel_id, firstErr.user_id)} - ${firstErr.error}）`,
        "warning"
      );
    } else {
      const firstErr = failed[0];
      toast(`${actionLabel}に失敗しました: ${firstErr.error}`, "error");
    }
  }

  async function executeMembershipAction(action, targetIds, skipConfirm = false) {
    if (!state.workspaceId || !state.snapshot || targetIds.length === 0 || state.busy) return;
    const actionLabel = action === "add" ? "追加" : "削除";
    const method = action === "add" ? "POST" : "DELETE";

    const usersMap = new Map(state.snapshot.users.map((u) => [u.id, u]));
    const chMap = new Map(state.snapshot.channels.map((c) => [c.id, c]));

    if (state.view === "channels") {
      const ch = chMap.get(state.selectedChannelId);
      if (!ch) return;
      const names = targetIds.map((uid) => {
        const u = usersMap.get(uid);
        return u ? u.real_name || u.name : uid;
      });
      if (!skipConfirm && targetIds.length > 1) {
        const ok = await showConfirm(
          `#${ch.name} へのユーザー${actionLabel}`,
          `以下の ${targetIds.length} 名を #${ch.name} ${action === "add" ? "に追加" : "から削除"}しますか？`,
          names,
          action === "remove"
        );
        if (!ok) return;
      }
      state.busy = true;
      renderDetail();
      try {
        const res = await apiFetch(
          `/api/workspaces/${encodeURIComponent(state.workspaceId)}/channels/${encodeURIComponent(ch.id)}/members`,
          { method, body: { user_ids: targetIds } }
        );
        applyLocalMembershipUpdate([ch.id], res.succeeded || [], action);
        for (const uid of res.succeeded || []) {
          state.selectedJoinedIds.delete(uid);
          state.selectedAvailableIds.delete(uid);
        }
        reportBatchResult(actionLabel, res, (_cid, uid) => {
          const u = usersMap.get(uid);
          return u ? u.real_name || u.name : uid;
        });
      } catch (err) {
        toast(`エラー: ${err.message}`, "error");
      } finally {
        state.busy = false;
        renderSidebar();
        renderDetail();
      }
    } else {
      const user = usersMap.get(state.selectedUserId);
      if (!user) return;
      const userLabel = user.real_name || user.name;
      const chNames = targetIds.map((cid) => {
        const c = chMap.get(cid);
        return c ? `#${c.name}` : cid;
      });
      if (!skipConfirm && targetIds.length > 1) {
        const ok = await showConfirm(
          `${userLabel} のチャンネル${actionLabel}`,
          `以下の ${targetIds.length} チャンネル${action === "add" ? "に" : "から"} ${userLabel} を${actionLabel}しますか？`,
          chNames,
          action === "remove"
        );
        if (!ok) return;
      }
      state.busy = true;
      renderDetail();
      try {
        const res = await apiFetch(
          `/api/workspaces/${encodeURIComponent(state.workspaceId)}/users/${encodeURIComponent(user.id)}/channels`,
          { method, body: { channel_ids: targetIds } }
        );
        applyLocalMembershipUpdate(res.succeeded || [], [user.id], action);
        for (const cid of res.succeeded || []) {
          state.selectedJoinedIds.delete(cid);
          state.selectedAvailableIds.delete(cid);
        }
        reportBatchResult(actionLabel, res, (cid) => {
          const c = chMap.get(cid);
          return c ? `#${c.name}` : cid;
        });
      } catch (err) {
        toast(`エラー: ${err.message}`, "error");
      } finally {
        state.busy = false;
        renderSidebar();
        renderDetail();
      }
    }
  }

  async function loadConfig(preferredWsId = null) {
    const data = await apiFetch("/api/config");
    state.config = data;
    if (preferredWsId && data.workspaces.some((w) => w.id === preferredWsId)) {
      state.workspaceId = preferredWsId;
    } else if (!state.workspaceId || !data.workspaces.some((w) => w.id === state.workspaceId)) {
      state.workspaceId = data.workspaces[0]?.id || null;
    }
    applyDefaultFiltersFromConfig();
    renderWorkspaceSwitcher();
    renderBanners();
  }

  async function loadWorkspaceData(forceRefresh = false) {
    if (!state.workspaceId) {
      state.snapshot = null;
      state.lastError = "ワークスペースが登録されていません。「設定」から追加してください。";
      renderSidebar();
      renderDetail();
      renderBanners();
      return;
    }
    state.loading = true;
    state.lastError = "";
    clearSelections();
    renderDetail();

    try {
      const qs = forceRefresh ? "?refresh=1" : "";
      const snap = await apiFetch(`/api/workspaces/${encodeURIComponent(state.workspaceId)}/data${qs}`);
      state.snapshot = snap;
      // 選択中の要素がまだ存在するなら維持、なければ先頭を選択
      const filteredChannels = getFilteredChannels();
      if (!filteredChannels.some((c) => c.id === state.selectedChannelId)) {
        state.selectedChannelId = filteredChannels[0]?.id || snap.channels[0]?.id || null;
      }
      const filteredUsers = getFilteredUsers(false);
      if (!filteredUsers.some((u) => u.id === state.selectedUserId)) {
        state.selectedUserId = filteredUsers[0]?.id || snap.users[0]?.id || null;
      }
      if (forceRefresh) {
        toast("最新データを取得しました。", "success");
      }
    } catch (err) {
      state.snapshot = null;
      state.lastError = err.message;
      toast(err.message, "error");
    } finally {
      state.loading = false;
      renderBanners();
      renderSidebar();
      renderDetail();
      resetDetailScroll();
    }
  }

  async function handleResetDemo() {
    if (!state.workspaceId) return;
    const ok = await showConfirm(
      "デモ状態のリセット",
      "現在のデモワークスペースの参加状態を初期データ（demo_data.json）に戻しますか？",
      [],
      false
    );
    if (!ok) return;
    try {
      const snap = await apiFetch(`/api/workspaces/${encodeURIComponent(state.workspaceId)}/demo/reset`, {
        method: "POST",
      });
      state.snapshot = snap;
      clearSelections();
      renderSidebar();
      renderDetail();
      resetDetailScroll();
      toast("デモデータを初期状態に戻しました。", "success");
    } catch (err) {
      toast(err.message, "error");
    }
  }

  // ---- 設定モーダル ----
  function renderSettingsModal() {
    const cfg = state.config;
    if (!cfg) return;
    const existsText = cfg.config_exists ? "読み込み済み" : "未作成（保存時に自動生成されます）";
    const sdkText = cfg.has_slack_sdk ? "slack_sdk 利用可能" : "標準ライブラリ urllib で動作";
    els.settingsConfigInfo.textContent = `設定ファイル: ${cfg.config_file}（${existsText}） / API通信: ${sdkText}`;

    const workspaces = cfg.workspaces || [];
    if (workspaces.length === 0) {
      els.workspaceSettingsList.innerHTML = `<div class="panel-empty">登録されているワークスペースはありません。</div>`;
    } else {
      els.workspaceSettingsList.innerHTML = workspaces
        .map((ws) => {
          const isDemo = ws.mode === "demo";
          const modeBadge = `<span class="badge badge-mode ${isDemo ? "demo" : "slack"}">${isDemo ? "デモ" : "Slack API"}</span>`;
          let tokenInfo = "トークン不要（demo_data.json使用）";
          if (!isDemo) {
            if (ws.token_env_var) {
              tokenInfo = `トークン: ${ws.token_env_var} (${ws.token_configured ? "環境変数設定済み" : "環境変数未設定"})`;
            } else if (ws.token_configured) {
              tokenInfo = `トークン: ${ws.token_masked}`;
            } else {
              tokenInfo = "トークン: 未設定";
            }
          }
          return `
            <div class="ws-card">
              <div class="ws-card-info">
                <div class="ws-card-title">${escapeHtml(ws.name)} ${modeBadge}</div>
                <div class="ws-card-meta">ID: <code>${escapeHtml(ws.id)}</code> · ${escapeHtml(tokenInfo)}</div>
                ${ws.description ? `<div class="ws-card-meta">${escapeHtml(ws.description)}</div>` : ""}
              </div>
              <div class="ws-card-actions">
                <button class="btn btn-secondary btn-sm" data-ws-action="test" data-id="${escapeHtml(ws.id)}">接続テスト</button>
                <button class="btn btn-secondary btn-sm" data-ws-action="edit" data-id="${escapeHtml(ws.id)}">編集</button>
                <button class="btn btn-danger-outline btn-sm" data-ws-action="delete" data-id="${escapeHtml(ws.id)}">削除</button>
              </div>
            </div>`;
        })
        .join("");
    }

    const d = cfg.defaults || {};
    els.defIncludePrivate.checked = Boolean(d.include_private_channels);
    els.defIncludeArchived.checked = Boolean(d.include_archived_channels);
    els.defIncludeBots.checked = Boolean(d.include_bots);
    els.defIncludeDeactivated.checked = Boolean(d.include_deactivated);
  }

  function openWorkspaceForm(ws = null) {
    els.workspaceForm.hidden = false;
    if (ws) {
      els.workspaceFormTitle.textContent = `ワークスペースを編集: ${ws.name}`;
      els.wsFormOriginalId.value = ws.id;
      els.wsFormId.value = ws.id;
      els.wsFormName.value = ws.name;
      els.wsFormMode.value = ws.mode;
      els.wsFormToken.value = ws.token_masked || "";
      els.wsFormTokenHint.textContent = "空欄またはマスク表示のまま保存すると既存トークンを保持します。";
      els.wsFormDescription.value = ws.description || "";
    } else {
      els.workspaceFormTitle.textContent = "ワークスペースを新規追加";
      els.wsFormOriginalId.value = "";
      els.wsFormId.value = "";
      els.wsFormName.value = "";
      els.wsFormMode.value = "slack";
      els.wsFormToken.value = "";
      els.wsFormTokenHint.textContent = "xoxb-... / xoxp-... または環境変数参照 ${SLACK_TOKEN_DEV} を指定できます。";
      els.wsFormDescription.value = "";
    }
    toggleTokenFieldVisibility();
    els.wsFormId.focus();
  }

  function toggleTokenFieldVisibility() {
    els.wsFormTokenField.hidden = els.wsFormMode.value === "demo";
  }

  async function openSettingsModal() {
    try {
      await loadConfig(state.workspaceId);
    } catch (err) {
      toast(err.message, "error");
    }
    els.workspaceForm.hidden = true;
    renderSettingsModal();
    openModal("settingsModal");
  }

  // ---- 履歴モーダル ----
  async function loadAuditTable() {
    els.auditTableBody.innerHTML = `<tr><td colspan="6" class="panel-empty">読み込み中...</td></tr>`;
    const onlyCurrent = els.chkAuditCurrentOnly.checked && state.workspaceId;
    const qs = onlyCurrent ? `?workspace_id=${encodeURIComponent(state.workspaceId)}&limit=100` : "?limit=100";
    try {
      const data = await apiFetch(`/api/audit${qs}`);
      const entries = data.entries || [];
      if (entries.length === 0) {
        els.auditTableBody.innerHTML = `<tr><td colspan="6" class="panel-empty">操作履歴はまだありません。</td></tr>`;
        return;
      }
      els.auditTableBody.innerHTML = entries
        .map((e) => {
          const actionText = e.action === "add" ? "追加" : "削除";
          const resultHtml = e.ok
            ? `<span class="audit-ok">成功</span>`
            : `<span class="audit-ng">失敗</span> ${escapeHtml(e.error || "")}`;
          return `
            <tr>
              <td>${escapeHtml(formatTimestamp(e.timestamp))}</td>
              <td>${escapeHtml(e.workspace_name || e.workspace_id)}</td>
              <td>${actionText}</td>
              <td>#${escapeHtml(e.channel_name || e.channel_id)}</td>
              <td>${escapeHtml(e.user_name || e.user_id)}</td>
              <td>${resultHtml}</td>
            </tr>`;
        })
        .join("");
    } catch (err) {
      els.auditTableBody.innerHTML = `<tr><td colspan="6" class="panel-empty">履歴の取得に失敗しました: ${escapeHtml(err.message)}</td></tr>`;
    }
  }

  // ---- イベントバインド ----
  function bindEvents() {
    els.workspaceSelect.addEventListener("change", async () => {
      state.workspaceId = els.workspaceSelect.value;
      state.selectedChannelId = null;
      state.selectedUserId = null;
      els.sidebarSearch.value = "";
      els.joinedSearch.value = "";
      els.availableSearch.value = "";
      renderWorkspaceSwitcher();
      await loadWorkspaceData(false);
    });

    const switchView = (nextView) => {
      if (state.view === nextView) return;
      state.view = nextView;
      els.tabChannels.classList.toggle("active", nextView === "channels");
      els.tabUsers.classList.toggle("active", nextView === "users");
      els.tabChannels.setAttribute("aria-selected", String(nextView === "channels"));
      els.tabUsers.setAttribute("aria-selected", String(nextView === "users"));
      els.sidebarSearch.value = "";
      els.joinedSearch.value = "";
      els.availableSearch.value = "";
      clearSelections();
      renderSidebar();
      renderDetail();
      resetDetailScroll();
    };
    els.tabChannels.addEventListener("click", () => switchView("channels"));
    els.tabUsers.addEventListener("click", () => switchView("users"));

    els.btnRefresh.addEventListener("click", () => loadWorkspaceData(true));
    els.btnRetryLoad.addEventListener("click", () => loadWorkspaceData(true));
    els.btnSettings.addEventListener("click", openSettingsModal);
    els.btnErrorOpenSettings.addEventListener("click", openSettingsModal);

    els.btnAudit.addEventListener("click", () => {
      openModal("auditModal");
      loadAuditTable();
    });
    els.chkAuditCurrentOnly.addEventListener("change", loadAuditTable);
    els.btnReloadAudit.addEventListener("click", loadAuditTable);

    els.sidebarSearch.addEventListener("input", renderSidebar);
    els.channelTypeFilter.addEventListener("change", renderSidebar);
    els.chkShowArchived.addEventListener("change", () => {
      renderSidebar();
      renderDetail();
    });
    els.chkShowWorkSpaceUsers.addEventListener("change", renderSidebar);
    els.chkShowGuests.addEventListener("change", renderSidebar);
    els.chkShowExternal.addEventListener("change", renderSidebar);
    els.chkShowBots.addEventListener("change", () => {
      renderSidebar();
      renderDetail();
    });
    els.chkShowDeactivated.addEventListener("change", () => {
      renderSidebar();
      renderDetail();
    });

    const onChannelMemberFilterChange = () => {
      clearSelections();
      renderDetail();
    };
    els.chkFilterWorkspaceUsers.addEventListener("change", onChannelMemberFilterChange);
    els.chkFilterGuests.addEventListener("change", onChannelMemberFilterChange);
    els.chkFilterExternal.addEventListener("change", onChannelMemberFilterChange);
    els.chkFilterBots.addEventListener("change", onChannelMemberFilterChange);

    els.joinedSearch.addEventListener("input", renderDetail);
    els.availableSearch.addEventListener("input", renderDetail);

    els.sidebarList.addEventListener("click", (ev) => {
      const li = ev.target.closest(".sidebar-item");
      if (!li) return;
      const id = li.dataset.id;
      if (state.view === "channels") {
        state.selectedChannelId = id;
      } else {
        state.selectedUserId = id;
      }
      clearSelections();
      renderSidebar();
      renderDetail();
      resetDetailScroll();
    });

    const onListClick = (ev) => {
      const btn = ev.target.closest("[data-row-action]");
      if (btn && !btn.disabled) {
        const action = btn.dataset.rowAction;
        const id = btn.dataset.id;
        executeMembershipAction(action, [id], true);
      }
    };
    const onListChange = (ev) => {
      const chk = ev.target.closest(".item-checkbox");
      if (!chk) return;
      const id = chk.dataset.id;
      const set = chk.dataset.panel === "joined" ? state.selectedJoinedIds : state.selectedAvailableIds;
      if (chk.checked) set.add(id);
      else set.delete(id);
      renderDetail();
    };

    els.joinedList.addEventListener("click", onListClick);
    els.availableList.addEventListener("click", onListClick);
    els.joinedList.addEventListener("change", onListChange);
    els.availableList.addEventListener("change", onListChange);

    els.chkSelectAllJoined.addEventListener("change", (ev) => {
      const checks = els.joinedList.querySelectorAll(".item-checkbox:not(:disabled)");
      for (const chk of checks) {
        if (ev.target.checked) state.selectedJoinedIds.add(chk.dataset.id);
        else state.selectedJoinedIds.delete(chk.dataset.id);
      }
      renderDetail();
    });

    els.chkSelectAllAvailable.addEventListener("change", (ev) => {
      const checks = els.availableList.querySelectorAll(".item-checkbox:not(:disabled)");
      for (const chk of checks) {
        if (ev.target.checked) state.selectedAvailableIds.add(chk.dataset.id);
        else state.selectedAvailableIds.delete(chk.dataset.id);
      }
      renderDetail();
    });

    els.btnBulkRemove.addEventListener("click", () => {
      executeMembershipAction("remove", Array.from(state.selectedJoinedIds), false);
    });
    els.btnBulkAdd.addEventListener("click", () => {
      executeMembershipAction("add", Array.from(state.selectedAvailableIds), false);
    });

    // モーダル閉じる
    document.querySelectorAll("[data-close]").forEach((btn) => {
      btn.addEventListener("click", () => closeModal(btn.dataset.close));
    });
    document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
      backdrop.addEventListener("click", (ev) => {
        if (ev.target === backdrop) closeModal(backdrop.id);
      });
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        for (const id of ["confirmModal", "auditModal", "settingsModal"]) {
          const m = document.getElementById(id);
          if (m && !m.hidden) {
            closeModal(id);
            break;
          }
        }
      }
    });

    els.btnConfirmCancel.addEventListener("click", () => closeModal("confirmModal"));
    els.btnConfirmOk.addEventListener("click", () => {
      if (confirmResolver) {
        const resolve = confirmResolver;
        confirmResolver = null;
        els.confirmModal.hidden = true;
        resolve(true);
      }
    });

    // 設定モーダル操作
    els.btnNewWorkspace.addEventListener("click", () => openWorkspaceForm(null));
    els.btnCancelWorkspaceForm.addEventListener("click", () => {
      els.workspaceForm.hidden = true;
    });
    els.wsFormMode.addEventListener("change", toggleTokenFieldVisibility);

    els.btnReloadConfig.addEventListener("click", async () => {
      try {
        const data = await apiFetch("/api/config/reload", { method: "POST" });
        state.config = data;
        applyDefaultFiltersFromConfig();
        renderWorkspaceSwitcher();
        renderSettingsModal();
        toast("config.json を再読込しました。", "success");
        await loadWorkspaceData(false);
      } catch (err) {
        toast(err.message, "error");
      }
    });

    els.workspaceSettingsList.addEventListener("click", async (ev) => {
      const btn = ev.target.closest("[data-ws-action]");
      if (!btn) return;
      const action = btn.dataset.wsAction;
      const wsId = btn.dataset.id;
      const ws = (state.config?.workspaces || []).find((w) => w.id === wsId);
      if (!ws) return;

      if (action === "edit") {
        openWorkspaceForm(ws);
      } else if (action === "test") {
        btn.disabled = true;
        const orig = btn.textContent;
        btn.textContent = "確認中...";
        try {
          const res = await apiFetch(`/api/workspaces/${encodeURIComponent(wsId)}/test`, {
            method: "POST",
          });
          toast(`${ws.name}: ${res.message}`, "success");
        } catch (err) {
          toast(`${ws.name}: ${err.message}`, "error");
        } finally {
          btn.disabled = false;
          btn.textContent = orig;
        }
      } else if (action === "delete") {
        const ok = await showConfirm(
          "ワークスペース設定の削除",
          `「${ws.name}」（ID: ${ws.id}）を config.json から削除しますか？`,
          [],
          true
        );
        if (!ok) return;
        try {
          await apiFetch(`/api/workspaces/${encodeURIComponent(wsId)}`, { method: "DELETE" });
          toast(`ワークスペース「${ws.name}」を削除しました。`, "success");
          await loadConfig(state.workspaceId === wsId ? null : state.workspaceId);
          renderSettingsModal();
          await loadWorkspaceData(false);
        } catch (err) {
          toast(err.message, "error");
        }
      }
    });

    els.workspaceForm.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const origId = els.wsFormOriginalId.value.trim();
      const payload = {
        id: els.wsFormId.value.trim(),
        name: els.wsFormName.value.trim(),
        mode: els.wsFormMode.value,
        token: els.wsFormMode.value === "demo" ? "" : els.wsFormToken.value.trim(),
        description: els.wsFormDescription.value.trim(),
      };
      try {
        if (origId) {
          await apiFetch(`/api/workspaces/${encodeURIComponent(origId)}`, {
            method: "PUT",
            body: payload,
          });
          toast(`「${payload.name}」を更新しました。`, "success");
        } else {
          await apiFetch("/api/workspaces", { method: "POST", body: payload });
          toast(`「${payload.name}」を追加しました。`, "success");
        }
        els.workspaceForm.hidden = true;
        await loadConfig(payload.id);
        renderSettingsModal();
        await loadWorkspaceData(true);
      } catch (err) {
        toast(err.message, "error");
      }
    });

    els.btnSaveDefaults.addEventListener("click", async () => {
      try {
        const res = await apiFetch("/api/config/defaults", {
          method: "PUT",
          body: {
            include_private_channels: els.defIncludePrivate.checked,
            include_archived_channels: els.defIncludeArchived.checked,
            include_bots: els.defIncludeBots.checked,
            include_deactivated: els.defIncludeDeactivated.checked,
          },
        });
        state.config.defaults = res.defaults;
        state.config.config_exists = true;
        state.config.using_default_demo = false;
        applyDefaultFiltersFromConfig();
        renderSettingsModal();
        renderBanners();
        renderSidebar();
        renderDetail();
        toast("デフォルト表示設定を保存しました。", "success");
      } catch (err) {
        toast(err.message, "error");
      }
    });
  }

  async function init() {
    bindEvents();
    try {
      await loadConfig();
      await loadWorkspaceData(false);
    } catch (err) {
      state.lastError = `初期化に失敗しました: ${err.message}`;
      renderDetail();
    }
  }

  init();
})();
