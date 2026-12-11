document.addEventListener("DOMContentLoaded", function () {
    console.log("Class Record Analyzer frontend loaded.");

    // ==========================================
    // GRADES PAGE: SEARCH AND FILTERS
    // ==========================================

    const searchInput = document.getElementById("studentSearch");
    const termFilter = document.getElementById("termFilter");
    const statusFilter = document.getElementById("statusFilter");
    const resetButton = document.getElementById("resetFilters");
    const gradeTableBody = document.getElementById("gradeTableBody");
    const gradeEmptyState = document.getElementById("gradeEmptyState");
    const gradeRecordCount = document.getElementById("recordCount");

    if (
        searchInput &&
        termFilter &&
        statusFilter &&
        resetButton &&
        gradeTableBody
    ) {
        const gradeRows = Array.from(gradeTableBody.querySelectorAll("tr"));

        function filterGrades() {
            const searchValue = searchInput.value.trim().toLowerCase();
            const selectedTerm = termFilter.value;
            const selectedStatus = statusFilter.value;

            let visibleCount = 0;

            gradeRows.forEach(function (row) {
                const studentName = row.dataset.name || "";
                const studentId = row.dataset.id || "";
                const studentTerm = row.dataset.term || "";
                const studentStatus = row.dataset.status || "";

                const matchesSearch =
                    studentName.includes(searchValue) ||
                    studentId.includes(searchValue);

                const matchesTerm =
                    selectedTerm === "all" ||
                    studentTerm === selectedTerm;

                const matchesStatus =
                    selectedStatus === "all" ||
                    studentStatus === selectedStatus;

                const shouldShow =
                    matchesSearch && matchesTerm && matchesStatus;

                row.classList.toggle("d-none", !shouldShow);

                if (shouldShow) {
                    visibleCount++;
                }
            });

            if (gradeRecordCount) {
                gradeRecordCount.textContent =
                    `Showing ${visibleCount} of ${gradeRows.length} sample records`;
            }

            if (gradeEmptyState) {
                gradeEmptyState.classList.toggle("d-none", visibleCount !== 0);
            }

            gradeTableBody.classList.toggle("d-none", visibleCount === 0);
        }

        searchInput.addEventListener("input", filterGrades);
        termFilter.addEventListener("change", filterGrades);
        statusFilter.addEventListener("change", filterGrades);

        resetButton.addEventListener("click", function () {
            searchInput.value = "";
            termFilter.value = "all";
            statusFilter.value = "all";

            filterGrades();
        });

        filterGrades();
    }

    // ==========================================
    // CLASS RECORD PAGE: SEARCH AND FILTERS
    // ==========================================

    const recordSearch = document.getElementById("recordSearch");
    const recordStatus = document.getElementById("recordStatus");
    const resetRecordFilters = document.getElementById("resetRecordFilters");
    const classRecordBody = document.getElementById("classRecordBody");
    const recordEmptyState = document.getElementById("recordEmptyState");
    const classRecordCount = document.getElementById("recordCount");

    if (
        recordSearch &&
        recordStatus &&
        resetRecordFilters &&
        classRecordBody
    ) {
        const classRecordRows = Array.from(
            classRecordBody.querySelectorAll("tr")
        );

        function filterClassRecords() {
            const keyword = recordSearch.value.trim().toLowerCase();
            const selectedStatus = recordStatus.value;

            let visibleCount = 0;

            classRecordRows.forEach(function (row) {
                const studentName = row.dataset.name || "";
                const studentId = row.dataset.id || "";
                const studentStatus = row.dataset.status || "";

                const matchesSearch =
                    studentName.includes(keyword) ||
                    studentId.includes(keyword);

                const matchesStatus =
                    selectedStatus === "all" ||
                    studentStatus === selectedStatus;

                const shouldShow = matchesSearch && matchesStatus;

                row.classList.toggle("d-none", !shouldShow);

                if (shouldShow) {
                    visibleCount++;
                }
            });

            if (classRecordCount) {
                classRecordCount.textContent =
                    `Showing ${visibleCount} of ${classRecordRows.length} sample records`;
            }

            if (recordEmptyState) {
                recordEmptyState.classList.toggle("d-none", visibleCount !== 0);
            }

            classRecordBody.classList.toggle("d-none", visibleCount === 0);
        }

        recordSearch.addEventListener("input", filterClassRecords);
        recordStatus.addEventListener("change", filterClassRecords);

        resetRecordFilters.addEventListener("click", function () {
            recordSearch.value = "";
            recordStatus.value = "all";

            filterClassRecords();
        });

        filterClassRecords();

        // CLASS RECORD: CSV EXPORT

        const exportButton = document.getElementById("exportClassRecord");

        if (exportButton) {
            exportButton.addEventListener("click", function () {
                const visibleRows = classRecordRows.filter(
                    row => !row.classList.contains("d-none")
                );

                if (visibleRows.length === 0) {
                    alert("There are no visible records to export.");
                    return;
                }

                const headers = [
                    "Student ID",
                    "Student Name",
                    "Quiz",
                    "Assignment",
                    "Exam",
                    "Computed Grade",
                    "Transmuted Grade",
                    "Status"
                ];

                const csvRows = [headers];

                visibleRows.forEach(function (row) {
                    const values = Array.from(row.cells).map(
                        cell => cell.innerText.trim()
                    );

                    csvRows.push(values);
                });

                function escapeCSV(value) {
                    return '"' + String(value).replace(/"/g, '""') + '"';
                }

                const csvContent = csvRows
                    .map(row => row.map(escapeCSV).join(","))
                    .join("\r\n");

                const blob = new Blob(["\uFEFF" + csvContent], {
                    type: "text/csv;charset=utf-8;"
                });

                const url = URL.createObjectURL(blob);
                const link = document.createElement("a");

                link.href = url;
                link.download = "class-record-demo.csv";

                document.body.appendChild(link);
                link.click();
                link.remove();

                URL.revokeObjectURL(url);
            });
        }
    }
});
