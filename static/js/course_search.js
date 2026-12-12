const searchInput = document.getElementById("course-search");
const courseItems = document.querySelectorAll(".course-item");
const availableCount = document.getElementById("available-count");
const noCourses = document.getElementById("no-courses");

function filterCourses() {
    const query = searchInput.value
        .toLowerCase()
        .replace(/\s+/g, "");

    let visibleCount = 0;

    courseItems.forEach(item => {
        const text = item.dataset.search
            .toLowerCase()
            .replace(/\s+/g, "");

        const matches = text.includes(query);

        item.classList.toggle("d-none", !matches);

        if (matches) {
            visibleCount++;
        }
    });

    availableCount.textContent = visibleCount;
    noCourses.classList.toggle("d-none", visibleCount !== 0);
}

searchInput.addEventListener("input", filterCourses);

filterCourses();