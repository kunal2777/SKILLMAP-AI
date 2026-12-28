document.addEventListener("DOMContentLoaded", function () {

    // Confirm before logout
    document.querySelectorAll(".logout-link").forEach(function (link) {
        link.addEventListener("click", function (event) {
            if (!confirm("Are you sure you want to logout?")) {
                event.preventDefault();
            }
        });
    });

    // Password visibility
    document.querySelectorAll("[data-toggle-password]").forEach(function (button) {
        button.addEventListener("click", function () {
            const input = document.getElementById(
                button.dataset.togglePassword
            );

            if (input) {
                input.type = input.type === "password" ? "text" : "password";
            }
        });
    });

    // Dismiss flash notifications
    document.querySelectorAll(".flash-dismiss").forEach(function (button) {
        button.addEventListener("click", function () {
            const flash = button.closest(".flash");
            if (flash) {
                flash.remove();
            }
        });
    });

    // ---------------- LIGHTWEIGHT SVG CHARTS ----------------

    function svgEl(tag, attrs) {
        const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
        Object.keys(attrs || {}).forEach(function (key) {
            el.setAttribute(key, String(attrs[key]));
        });
        return el;
    }

    function readChartData(container) {
        const sourceId = container.getAttribute("data-source");
        if (!sourceId) {
            return [];
        }
        const script = document.getElementById(sourceId);
        if (!script) {
            return [];
        }
        try {
            const parsed = JSON.parse(script.textContent || "[]");
            return Array.isArray(parsed) ? parsed : [];
        } catch (_err) {
            return [];
        }
    }

    function ensureTooltip(container) {
        let tip = container.querySelector(".chart-tooltip");
        if (!tip) {
            tip = document.createElement("div");
            tip.className = "chart-tooltip";
            tip.hidden = true;
            container.appendChild(tip);
        }
        return tip;
    }

    function attachTooltip(container, target, svg, xSvg, ySvg, vbW, vbH, text) {
        const tip = ensureTooltip(container);

        function show() {
            const leftPct = Math.max(12, Math.min(88, (xSvg / vbW) * 100));
            const topPct = Math.max(12, Math.min(92, (ySvg / vbH) * 100));
            tip.textContent = text;
            tip.style.left = leftPct + "%";
            tip.style.top = topPct + "%";
            tip.hidden = false;
        }

        function hide() {
            tip.hidden = true;
        }

        target.addEventListener("mouseenter", show);
        target.addEventListener("focus", show);
        target.addEventListener("mouseleave", hide);
        target.addEventListener("blur", hide);
        target.addEventListener("click", show);
    }

    function wrapLabel(text, maxChars) {
        const words = String(text || "").split(/\s+/);
        const lines = [];
        let current = "";
        words.forEach(function (word) {
            if (!current) {
                current = word;
            } else if ((current + " " + word).length <= maxChars) {
                current += " " + word;
            } else {
                lines.push(current);
                current = word;
            }
        });
        if (current) {
            lines.push(current);
        }
        return lines.slice(0, 2);
    }

    function renderHorizontalBars(container, items) {
        container.innerHTML = "";
        if (!items.length) {
            return;
        }
        const rowH = 44;
        const padTop = 14;
        const vbW = 460;
        const vbH = padTop + items.length * rowH + 22;
        const barX = 145;
        const barW = 245;

        const svg = svgEl("svg", {
            viewBox: "0 0 " + vbW + " " + vbH,
            class: "chart-svg",
            role: "img",
            "aria-label": "Skill breakdown horizontal bar chart"
        });

        // 65% strength threshold guide line
        const threshX = barX + barW * 0.65;
        svg.appendChild(svgEl("line", {
            x1: threshX,
            y1: 6,
            x2: threshX,
            y2: vbH - 18,
            stroke: "#3a9c76",
            "stroke-width": 1.2,
            "stroke-dasharray": "4 3"
        }));
        const threshText = svgEl("text", {
            x: threshX,
            y: vbH - 4,
            "text-anchor": "middle",
            fill: "#236c4b",
            "font-size": 10,
            "font-weight": 700
        });
        threshText.textContent = "65% Strength";
        svg.appendChild(threshText);

        items.forEach(function (item, idx) {
            const val = Math.max(0, Math.min(100, Number(item.value) || 0));
            const y = padTop + idx * rowH;
            const isStrong = val >= 65;

            const label = svgEl("text", {
                x: barX - 10,
                y: y + 17,
                "text-anchor": "end",
                fill: "#29243a",
                "font-size": 12,
                "font-weight": 600
            });
            label.textContent = item.label;
            svg.appendChild(label);

            svg.appendChild(svgEl("rect", {
                x: barX,
                y: y + 4,
                width: barW,
                height: 18,
                rx: 9,
                fill: "#eeeaf5"
            }));

            const fillW = Math.max(4, (val / 100) * barW);
            const bar = svgEl("rect", {
                x: barX,
                y: y + 4,
                width: fillW,
                height: 18,
                rx: 9,
                fill: isStrong ? "#3a9c76" : "#8872d9",
                tabindex: 0,
                role: "button",
                "aria-label": item.label + ": " + val + "%"
            });
            svg.appendChild(bar);

            const pct = svgEl("text", {
                x: barX + barW + 10,
                y: y + 17,
                fill: "#29243a",
                "font-size": 12,
                "font-weight": 700
            });
            pct.textContent = val + "%";
            svg.appendChild(pct);

            attachTooltip(
                container,
                bar,
                svg,
                barX + fillW / 2,
                y + 4,
                vbW,
                vbH,
                item.label + ": " + val + "% (" + (isStrong ? "Strong" : "Focus") + ")"
            );
        });

        container.appendChild(svg);
    }

    function renderRadarChart(container, items) {
        container.innerHTML = "";
        if (!items.length) {
            return;
        }
        if (items.length < 3) {
            renderHorizontalBars(container, items);
            return;
        }

        const vbW = 420;
        const vbH = 310;
        const cx = 210;
        const cy = 155;
        const radius = 92;
        const count = items.length;

        const svg = svgEl("svg", {
            viewBox: "0 0 " + vbW + " " + vbH,
            class: "chart-svg",
            role: "img",
            "aria-label": "Skill distribution radar chart"
        });

        // Concentric grid rings
        [25, 50, 75, 100].forEach(function (pct) {
            const r = (pct / 100) * radius;
            const ringPts = [];
            for (let i = 0; i < count; i++) {
                const angle = (-Math.PI / 2) + (i * 2 * Math.PI) / count;
                ringPts.push(
                    (cx + r * Math.cos(angle)).toFixed(1) + "," +
                    (cy + r * Math.sin(angle)).toFixed(1)
                );
            }
            svg.appendChild(svgEl("polygon", {
                points: ringPts.join(" "),
                fill: pct === 100 ? "rgba(238, 233, 255, 0.25)" : "none",
                stroke: "#e2daf4",
                "stroke-width": 1
            }));

            const ringLabel = svgEl("text", {
                x: cx + 4,
                y: cy - r + 10,
                fill: "#6e687c",
                "font-size": 9,
                "font-weight": 600
            });
            ringLabel.textContent = pct + "%";
            svg.appendChild(ringLabel);
        });

        // Axes & labels
        const dataPoints = [];
        items.forEach(function (item, i) {
            const angle = (-Math.PI / 2) + (i * 2 * Math.PI) / count;
            const cosA = Math.cos(angle);
            const sinA = Math.sin(angle);

            svg.appendChild(svgEl("line", {
                x1: cx,
                y1: cy,
                x2: (cx + radius * cosA).toFixed(1),
                y2: (cy + radius * sinA).toFixed(1),
                stroke: "#e2daf4",
                "stroke-width": 1
            }));

            const val = Math.max(0, Math.min(100, Number(item.value) || 0));
            const vr = (val / 100) * radius;
            dataPoints.push({
                x: cx + vr * cosA,
                y: cy + vr * sinA,
                label: item.label,
                value: val
            });

            const lx = cx + (radius + 22) * cosA;
            const ly = cy + (radius + 22) * sinA;
            let anchor = "middle";
            if (cosA > 0.25) {
                anchor = "start";
            } else if (cosA < -0.25) {
                anchor = "end";
            }

            const lines = wrapLabel(item.label, 14);
            const labelEl = svgEl("text", {
                x: lx.toFixed(1),
                y: (ly - (lines.length - 1) * 6).toFixed(1),
                "text-anchor": anchor,
                fill: "#29243a",
                "font-size": 11,
                "font-weight": 700
            });
            lines.forEach(function (line, lineIdx) {
                const tspan = svgEl("tspan", {
                    x: lx.toFixed(1),
                    dy: lineIdx === 0 ? "0" : "13"
                });
                tspan.textContent = line;
                labelEl.appendChild(tspan);
            });
            svg.appendChild(labelEl);
        });

        // Filled data polygon
        svg.appendChild(svgEl("polygon", {
            points: dataPoints.map(function (p) {
                return p.x.toFixed(1) + "," + p.y.toFixed(1);
            }).join(" "),
            fill: "rgba(136, 114, 217, 0.26)",
            stroke: "#8872d9",
            "stroke-width": 2.4
        }));

        // Interactive vertices
        dataPoints.forEach(function (pt) {
            const dot = svgEl("circle", {
                cx: pt.x.toFixed(1),
                cy: pt.y.toFixed(1),
                r: 5,
                fill: pt.value >= 65 ? "#3a9c76" : "#7057c4",
                stroke: "#ffffff",
                "stroke-width": 2,
                tabindex: 0,
                role: "button",
                "aria-label": pt.label + ": " + pt.value + "%"
            });
            svg.appendChild(dot);
            attachTooltip(
                container,
                dot,
                svg,
                pt.x,
                pt.y,
                vbW,
                vbH,
                pt.label + ": " + pt.value + "%"
            );
        });

        container.appendChild(svg);
    }

    function renderCareerBarsChart(container, items) {
        container.innerHTML = "";
        if (!items.length) {
            return;
        }

        const vbW = 620;
        const vbH = 260;
        const padLeft = 42;
        const padRight = 18;
        const padTop = 26;
        const plotH = 160;
        const plotW = vbW - padLeft - padRight;
        const slotW = plotW / items.length;
        const barW = Math.min(54, slotW * 0.56);

        const svg = svgEl("svg", {
            viewBox: "0 0 " + vbW + " " + vbH,
            class: "chart-svg",
            role: "img",
            "aria-label": "Career assessment score comparison bar chart"
        });

        // Gridlines
        [0, 25, 50, 75, 100].forEach(function (pct) {
            const y = padTop + plotH - (pct / 100) * plotH;
            svg.appendChild(svgEl("line", {
                x1: padLeft,
                y1: y,
                x2: vbW - padRight,
                y2: y,
                stroke: pct === 0 ? "#d9d1ee" : "#efeaf9",
                "stroke-width": 1
            }));
            const tick = svgEl("text", {
                x: padLeft - 8,
                y: y + 4,
                "text-anchor": "end",
                fill: "#6e687c",
                "font-size": 10,
                "font-weight": 600
            });
            tick.textContent = pct + "%";
            svg.appendChild(tick);
        });

        items.forEach(function (item, idx) {
            const centerX = padLeft + slotW * idx + slotW / 2;
            const barX = centerX - barW / 2;
            const isAssessed = Boolean(item.assessed) && item.score !== null && item.score !== undefined;

            if (isAssessed) {
                const score = Math.max(0, Math.min(100, Number(item.score) || 0));
                const h = Math.max(6, (score / 100) * plotH);
                const y = padTop + plotH - h;
                const bar = svgEl("rect", {
                    x: barX,
                    y: y,
                    width: barW,
                    height: h,
                    rx: 8,
                    fill: score >= 65 ? "#3a9c76" : "#8872d9",
                    tabindex: 0,
                    role: "button",
                    "aria-label": item.name + ": " + score + "%"
                });
                svg.appendChild(bar);

                const valText = svgEl("text", {
                    x: centerX,
                    y: y - 7,
                    "text-anchor": "middle",
                    fill: "#29243a",
                    "font-size": 11,
                    "font-weight": 700
                });
                valText.textContent = score + "%";
                svg.appendChild(valText);

                attachTooltip(
                    container,
                    bar,
                    svg,
                    centerX,
                    y,
                    vbW,
                    vbH,
                    item.name + ": " + score + "% assessed"
                );
            } else {
                const h = 24;
                const y = padTop + plotH - h;
                const placeholder = svgEl("rect", {
                    x: barX,
                    y: y,
                    width: barW,
                    height: h,
                    rx: 6,
                    fill: "#f8f7fc",
                    stroke: "#cfc6ea",
                    "stroke-width": 1.5,
                    "stroke-dasharray": "4 3",
                    tabindex: 0,
                    role: "button",
                    "aria-label": item.name + ": Not assessed"
                });
                svg.appendChild(placeholder);

                const naText = svgEl("text", {
                    x: centerX,
                    y: y - 7,
                    "text-anchor": "middle",
                    fill: "#6e687c",
                    "font-size": 10,
                    "font-weight": 600
                });
                naText.textContent = "Unassessed";
                svg.appendChild(naText);

                attachTooltip(
                    container,
                    placeholder,
                    svg,
                    centerX,
                    y,
                    vbW,
                    vbH,
                    item.name + ": Not assessed yet"
                );
            }

            const lines = wrapLabel(item.name, 12);
            const nameEl = svgEl("text", {
                x: centerX,
                y: padTop + plotH + 18,
                "text-anchor": "middle",
                fill: "#29243a",
                "font-size": 11,
                "font-weight": 600
            });
            lines.forEach(function (line, lineIdx) {
                const tspan = svgEl("tspan", {
                    x: centerX,
                    dy: lineIdx === 0 ? "0" : "13"
                });
                tspan.textContent = line;
                nameEl.appendChild(tspan);
            });
            svg.appendChild(nameEl);
        });

        container.appendChild(svg);
    }

    function renderDonutChart(container, completed, pending) {
        container.innerHTML = "";
        const done = Math.max(0, Number(completed) || 0);
        const left = Math.max(0, Number(pending) || 0);
        const total = done + left;
        const pct = total > 0 ? Math.round((done / total) * 100) : 0;

        const size = 140;
        const r = 52;
        const c = 2 * Math.PI * r;
        const dashOffset = c - (pct / 100) * c;

        const svg = svgEl("svg", {
            viewBox: "0 0 " + size + " " + size,
            class: "chart-svg",
            role: "img",
            tabindex: 0,
            "aria-label": pct + "% completed (" + done + " completed, " + left + " pending)"
        });

        svg.appendChild(svgEl("circle", {
            cx: 70,
            cy: 70,
            r: r,
            fill: "none",
            stroke: "#e9e4f3",
            "stroke-width": 14
        }));

        if (pct > 0) {
            svg.appendChild(svgEl("circle", {
                cx: 70,
                cy: 70,
                r: r,
                fill: "none",
                stroke: "#8872d9",
                "stroke-width": 14,
                "stroke-linecap": "round",
                "stroke-dasharray": c.toFixed(2),
                "stroke-dashoffset": dashOffset.toFixed(2),
                transform: "rotate(-90 70 70)"
            }));
        }

        const pctText = svgEl("text", {
            x: 70,
            y: 68,
            "text-anchor": "middle",
            fill: "#29243a",
            "font-size": 24,
            "font-weight": 800
        });
        pctText.textContent = pct + "%";
        svg.appendChild(pctText);

        const subText = svgEl("text", {
            x: 70,
            y: 86,
            "text-anchor": "middle",
            fill: "#6e687c",
            "font-size": 11,
            "font-weight": 600
        });
        subText.textContent = "Completed";
        svg.appendChild(subText);

        attachTooltip(
            container,
            svg,
            svg,
            70,
            24,
            size,
            size,
            "Completed: " + done + " · Pending: " + left
        );

        container.appendChild(svg);
    }

    function initCharts() {
        document.querySelectorAll("[data-chart]").forEach(function (container) {
            const type = container.getAttribute("data-chart");
            if (type === "radar") {
                renderRadarChart(container, readChartData(container));
            } else if (type === "career-bars") {
                renderCareerBarsChart(container, readChartData(container));
            } else if (type === "horizontal-bars") {
                renderHorizontalBars(container, readChartData(container));
            } else if (type === "donut") {
                renderDonutChart(
                    container,
                    container.getAttribute("data-completed"),
                    container.getAttribute("data-pending")
                );
            }
        });
    }

    initCharts();

    // ---------------- ROADMAP COMPLETION VIA FETCH ----------------

    const roadmapPercentage = document.getElementById("roadmap-percentage");
    const roadmapProgressBar = document.getElementById("roadmap-progress-bar");
    const roadmapProgressText = document.getElementById("roadmap-progress-text");
    const roadmapStatus = document.getElementById("roadmap-status");
    const roadmapDonut = document.getElementById("roadmap-donut-chart");
    const roadmapCompletedCount = document.getElementById("roadmap-completed-count");
    const roadmapPendingCount = document.getElementById("roadmap-pending-count");

    function updateRoadmapSkillBars(skillProgress) {
        if (!Array.isArray(skillProgress)) {
            return;
        }
        skillProgress.forEach(function (item) {
            const row = document.querySelector(
                '[data-skill-row="' + CSS.escape(item.skill) + '"]'
            );
            if (!row) {
                return;
            }
            const pctLabel = row.querySelector("[data-skill-pct]");
            const bar = row.querySelector("[data-skill-bar]");
            if (pctLabel) {
                pctLabel.textContent =
                    item.completed + "/" + item.total + " (" + item.percentage + "%)";
            }
            if (bar) {
                bar.style.width = item.percentage + "%";
            }
        });
    }

    document.querySelectorAll(".roadmap-checkbox").forEach(function (checkbox) {
        checkbox.addEventListener("change", function () {
            const form = checkbox.closest("form");
            const hidden = form.querySelector('input[name="completed"]');
            const statusText = form.querySelector(".roadmap-status-text");
            const targetCompleted = checkbox.checked ? "1" : "0";

            hidden.value = targetCompleted;
            checkbox.disabled = true;

            if (roadmapStatus) {
                roadmapStatus.hidden = true;
                roadmapStatus.textContent = "";
            }

            fetch(form.getAttribute("action") || window.location.pathname, {
                method: "POST",
                body: new FormData(form),
                headers: {
                    "X-Requested-With": "fetch",
                    "Accept": "application/json"
                }
            })
                .then(function (response) {
                    if (!response.ok) {
                        throw new Error("Request failed");
                    }
                    return response.json();
                })
                .then(function (data) {
                    if (!data || !data.ok) {
                        throw new Error("Invalid response");
                    }

                    if (roadmapPercentage) {
                        roadmapPercentage.textContent = data.percentage + "%";
                    }
                    if (roadmapProgressBar) {
                        roadmapProgressBar.style.width = data.percentage + "%";
                    }
                    if (roadmapProgressText) {
                        roadmapProgressText.textContent =
                            data.completed_count + " of " + data.total + " milestones completed.";
                    }
                    if (roadmapCompletedCount) {
                        roadmapCompletedCount.textContent = String(data.completed_count);
                    }
                    if (roadmapPendingCount && typeof data.pending_count === "number") {
                        roadmapPendingCount.textContent = String(data.pending_count);
                    }
                    if (roadmapDonut && typeof data.pending_count === "number") {
                        renderDonutChart(roadmapDonut, data.completed_count, data.pending_count);
                    }
                    updateRoadmapSkillBars(data.skill_progress);
                    form.classList.toggle("roadmap-item-done", Boolean(data.completed));

                    if (statusText) {
                        statusText.textContent = data.completed
                            ? "Completed ✓"
                            : "Mark as completed when finished";
                    }
                })
                .catch(function () {
                    checkbox.checked = !checkbox.checked;
                    hidden.value = checkbox.checked ? "1" : "0";
                    if (roadmapStatus) {
                        roadmapStatus.textContent =
                            "Could not save milestone progress. Please refresh and try again.";
                        roadmapStatus.hidden = false;
                    }
                })
                .finally(function () {
                    checkbox.disabled = false;
                });
        });
    });

    // ---------------- ASSESSMENT PROGRESS & INLINE VALIDATION ----------------

    const assessmentForm = document.getElementById("assessment-form");

    if (assessmentForm) {
        const questions = assessmentForm.querySelectorAll(".question-card");
        const progress = document.getElementById("assessment-progress");
        const countDisplay = document.getElementById("assessment-count");
        const errorBox = document.getElementById("assessment-error");

        function syncSelectedLabels() {
            questions.forEach(function (question) {
                question.querySelectorAll("label").forEach(function (label) {
                    const input = label.querySelector('input[type="radio"]');
                    if (input) {
                        label.classList.toggle("selected", input.checked);
                    }
                });
                if (question.querySelector('input[type="radio"]:checked')) {
                    question.classList.remove("question-card-error");
                }
            });
        }

        function updateProgress() {
            syncSelectedLabels();

            const answered = assessmentForm.querySelectorAll(
                'input[type="radio"]:checked'
            ).length;

            const percentage = questions.length
                ? (answered / questions.length) * 100
                : 0;

            if (progress) {
                progress.style.width = percentage + "%";
            }
            if (countDisplay) {
                countDisplay.textContent =
                    answered + " of " + questions.length + " answered";
            }
            if (errorBox && answered === questions.length) {
                errorBox.hidden = true;
                errorBox.textContent = "";
            }
        }

        assessmentForm.addEventListener("change", updateProgress);
        updateProgress();

        assessmentForm.addEventListener("submit", function (event) {
            const unanswered = [];

            questions.forEach(function (question, index) {
                const isAnswered = Boolean(
                    question.querySelector('input[type="radio"]:checked')
                );
                question.classList.toggle("question-card-error", !isAnswered);
                if (!isAnswered) {
                    unanswered.push(index + 1);
                }
            });

            if (unanswered.length > 0) {
                event.preventDefault();
                if (errorBox) {
                    errorBox.textContent =
                        "Please answer all questions. Unanswered question numbers: " +
                        unanswered.join(", ");
                    errorBox.hidden = false;
                }
                questions[unanswered[0] - 1].scrollIntoView({
                    behavior: "smooth",
                    block: "center"
                });
            }
        });
    }

});
