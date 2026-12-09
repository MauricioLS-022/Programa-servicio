// Gestión de alternancia entre modo de usuario nuevo y usuario existente en el formulario de Casa de Paz.
function openDeleteCdpModal() {
    const modal = document.getElementById('deleteCdpBlockedModal') || document.getElementById('deleteCdpModal');
    const input = document.getElementById('deleteCdpInput');
    const confirmButton = document.getElementById('btnConfirmDeleteCdp');

    if (!modal) return;

    modal.style.display = 'flex';
    modal.setAttribute('aria-hidden', 'false');

    if (input && confirmButton) {
        input.value = '';
        confirmButton.disabled = true;
        setTimeout(() => input.focus(), 50);
    }
}

function closeDeleteCdpModal() {
    document.querySelectorAll('.cdp-delete-modal').forEach((modal) => {
        modal.style.display = 'none';
        modal.setAttribute('aria-hidden', 'true');
    });
}

document.addEventListener('DOMContentLoaded', () => {
    const formCdp = document.getElementById('crudFormCdp') || document.querySelector('form.crud-form');
    const isEdit = formCdp ? (formCdp.dataset.isEdit === 'true' || formCdp.getAttribute('data-is-edit') === 'true') : false;

    const radioExistente = document.getElementById('modo_existente');
    const radioNuevo = document.getElementById('modo_nuevo');
    const seccionExistente = document.getElementById('seccion-usuario-existente');
    const seccionNuevo = document.getElementById('seccion-usuario-nuevo');

    const selectExistente = document.getElementById('usuario_existente_id');
    const inputNombre = document.getElementById('nombre');
    const inputApellido = document.getElementById('apellido');
    const inputUsername = document.getElementById('username');
    const inputPassword = document.getElementById('password');

    function toggleModoUsuario() {
        const esExistente = radioExistente && radioExistente.checked;

        if (seccionExistente) {
            seccionExistente.style.display = esExistente ? 'grid' : 'none';
        }
        if (seccionNuevo) {
            seccionNuevo.style.display = esExistente ? 'none' : 'grid';
        }

        if (selectExistente) {
            selectExistente.required = esExistente;
        }

        if (inputNombre) inputNombre.required = !esExistente;
        if (inputApellido) inputApellido.required = !esExistente;
        if (inputUsername) inputUsername.required = !esExistente;
        if (inputPassword) {
            inputPassword.required = !esExistente && !isEdit;
        }
    }

    if (radioExistente) radioExistente.addEventListener('change', toggleModoUsuario);
    if (radioNuevo) radioNuevo.addEventListener('change', toggleModoUsuario);

    toggleModoUsuario();

    const deleteModals = document.querySelectorAll('.cdp-delete-modal');
    const deleteInput = document.getElementById('deleteCdpInput');
    const confirmDeleteButton = document.getElementById('btnConfirmDeleteCdp');
    const deleteForm = document.getElementById('formEliminarCdp');

    if (deleteInput && confirmDeleteButton) {
        deleteInput.addEventListener('input', () => {
            confirmDeleteButton.disabled = deleteInput.value.trim().toUpperCase() !== 'ELIMINAR';
        });

        deleteInput.addEventListener('keydown', (event) => {
            if (event.key === 'Enter' && !confirmDeleteButton.disabled && deleteForm) {
                event.preventDefault();
                deleteForm.submit();
            }
        });
    }

    if (confirmDeleteButton && deleteForm) {
        confirmDeleteButton.addEventListener('click', () => deleteForm.submit());
    }

    deleteModals.forEach((modal) => {
        modal.addEventListener('click', (event) => {
            if (event.target === modal) closeDeleteCdpModal();
        });
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && Array.from(deleteModals).some((modal) => modal.style.display === 'flex')) {
            closeDeleteCdpModal();
        }
    });
});
